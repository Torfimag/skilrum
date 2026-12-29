/*
 * Test program that lends one page of memory and takes it back.
 *
 * It plays the part the file broker will have in the proof of concept. When to
 * lend and when to free is decided by the Rust logic. This program is the shell
 * around it: it passes on what happens and does what it is told.
 *
 * It offers a ROM session. The page holds a text that is unique to the test
 * run, taken from the ROM module "token". There is no file picker yet, so the
 * test plays a user who says yes at once and takes the file back after a while.
 *
 * Config: revoke="yes" frees the memory. revoke="no" disobeys the logic and
 *         keeps it. The latter is the twin that shows that the test can see a
 *         successful read.
 *         to_anyone="yes" disobeys in another way, and gives the memory to every
 *         viewer that has a session. It is the twin for the program "outsider".
 *
 *         copy_fails="room" makes the first copy too big for the memory there is.
 *         copy_fails="error" makes it fail when it is half done.
 *
 *         fails="..." makes something go wrong after two seconds, but only the
 *         first time it is started. Then it works as usual. This shows what is left
 *         of the first one when the second one is running.
 *         "hangs", "crashes"  what it says
 *         "waits"             asks for more memory than there is
 *         "lends", "copies"   gets an order that the logic would never give: to
 *                             lend to another viewer, or to copy twice
 *         checks="no" carries out such an order all the same. It is the twin.
 *
 * Rights: LOG, Timer, ROM "token", and ROM "panel" if it is to fail.
 */

#include <base/attached_ram_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <base/registry.h>
#include <base/sleep.h>
#include <root/component.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>
#include <util/string.h>

#include <logic.h>

namespace Lender {

	using namespace Genode;

	struct Copy;
	struct Viewer;
	struct Shell;
	struct Session_component;
	struct Root;
	struct Failure;
	struct Main;
}


/* the memory that is lent. Does not exist until the logic asks for it */
struct Lender::Copy : Noncopyable
{
	static constexpr size_t SIZE     = 4096,
	                        TOO_MUCH = 1024*1024*1024;

	/* what must be left for everything else when the copy is made */
	static constexpr size_t SPARE_RAM = 64*1024, SPARE_CAPS = 8;

	using Failure = String<8>;

	Env                          &_env;
	Attached_rom_dataspace const &_token;
	Failure                       _failure;   /* of the next copy */

	Constructible<Attached_ram_dataspace> _ram { };

	Copy(Env &env, Attached_rom_dataspace const &token, Failure const &failure)
	: _env(env), _token(token), _failure(failure) { }

	bool exists() const { return _ram.constructed(); }

	bool _room_for(size_t size) const
	{
		Pd_session::Stats const stats = _env.pd().stats();

		return stats.ram .avail().value >= size + SPARE_RAM
		    && stats.caps.avail().value >= SPARE_CAPS;
	}

	/*
	 * Return false if there is no copy. Then nothing is left of it either.
	 *
	 * That there is room must be checked first. When the memory is used up, Genode
	 * does not say no. It asks the parent for more and waits until it comes. Nobody
	 * would then get an answer from this program.
	 */
	bool make()
	{
		Failure const failure = _failure;
		_failure = "no";

		size_t const size = (failure == "room") ? TOO_MUCH : SIZE;

		if (!_room_for(size))
			return false;

		try {
			_ram.construct(_env.ram(), _env.rm(), size);
			if (failure == "error")
				throw Out_of_ram();
		}
		catch (...) {
			_ram.destruct();
			return false;
		}
		copy_cstring(_ram->local_addr<char>(), _token.local_addr<char const>(),
		             min(size_t(SIZE), _token.size()));
		return true;
	}

	Dataspace_capability cap() const
	{
		return exists() ? Dataspace_capability(_ram->cap())
		                : Dataspace_capability();
	}

	/*
	 * Core removes the memory from every address space it is attached to, waits
	 * until no processor core can reach it, and fills it with zeros before
	 * anyone else can get it.
	 */
	void free() { _ram.destruct(); }
};


/* a session, with a number that the viewer neither chooses nor sees */
struct Lender::Viewer : Noncopyable
{
	using Viewers = Registry<Viewer>;

	unsigned const number;

	Signal_context_capability sigh { };

	Viewers::Element _element;

	Viewer(Viewers &viewers, unsigned number)
	: number(number), _element(viewers, *this) { }
};


/*
 * Does what the Rust logic decides, and nothing else.
 *
 * It checks that an order to copy or to lend fits what it has done so far. Such a
 * check can only say no, and it never gives anyone a right. If an order does not fit,
 * something is wrong with the logic or with this program, and then it stops.
 */
struct Lender::Shell : Noncopyable
{
	Copy              &_copy;
	Timer::Connection &_timer;
	bool        const  _obey_logic;
	bool        const  _to_anyone;
	bool        const  _checks;

	Logic::Loan _loan        { };
	unsigned    _last_viewer = 0;
	Logic::Id   _copied      { };   /* who the copy was made for             */
	Logic::Id   _lent        { };   /* who can get the copy, zeros if nobody */
	Logic::Id   _shown       { };   /* what the user sees and can click on   */
	Logic::Id   _notified    { };   /* what the clock is running for         */

	Viewer::Viewers viewers { };

	void _handle_time_up(Duration) { event(Logic::Event::TIME_UP, _notified); }

	Timer::One_shot_timeout<Shell> _time_up {
		_timer, *this, &Shell::_handle_time_up };

	Shell(Copy &copy, Timer::Connection &timer, bool obey_logic, bool to_anyone,
	      bool checks)
	:
		_copy(copy), _timer(timer), _obey_logic(obey_logic), _to_anyone(to_anyone),
		_checks(checks)
	{ }

	/* never the same twice. 0 when there are no more, which the logic refuses */
	unsigned new_viewer() {
		return _last_viewer == ~0u ? 0 : ++_last_viewer; }

	void event(Logic::Event event, Logic::Id id)
	{
		Logic::Step const step = Logic::logic_loan_step(_loan, event, id);
		_loan = step.loan;
		_carry_out(step.action, step.id);
	}

	void user_takes_back() { event(Logic::Event::TAKE_BACK, _shown); }

	/* what this viewer may have right now */
	Dataspace_capability content(unsigned viewer) const
	{
		bool const allowed = _lent.viewer && (_lent.viewer == viewer || _to_anyone);
		return allowed ? _copy.cap() : Dataspace_capability();
	}

	/*
	 * Take back the file and never answer again, so that init starts this program
	 * once more, and the viewer with it. It must not exit instead. That was tried:
	 * init then starts this program again, but not the viewer.
	 */
	[[noreturn]] void _stop(auto &&... why)
	{
		_lent = { };
		_copy.free();
		error("stopped: ", why...);
		sleep_forever();
	}

	bool _copied_for(Logic::Id const id) const
	{
		return _copy.exists() && _copied.viewer  == id.viewer
		                      && _copied.request == id.request;
	}

	void _carry_out(Logic::Action action, Logic::Id const id)
	{
		using Logic::Action;
		using Logic::Event;

		switch (action) {

		case Action::OPEN_PICKER:
			log("viewer ", id.viewer, " asked, request ", id.request);

			/* an answer to another request, or for another viewer, must not count */
			event(Event::CONFIRM, { id.viewer, id.request + 1 });
			event(Event::CONFIRM, { id.viewer + 1, id.request });
			log(_copy.exists() ? "wrong answer accepted" : "wrong answers ignored");

			event(Event::CONFIRM, id);
			break;

		case Action::CLOSE_PICKER:
			/* there is no picker here, so it is closed already */
			event(Event::DECLINE, id);
			break;

		case Action::COPY:
			if (_checks && _copy.exists())
				_stop("told to copy while there is a copy");

			if (!_copy.make()) {
				log("no copy for viewer ", id.viewer);
				event(Event::COPY_FAILED, id);
				break;
			}
			_copied = id;
			log("copied for viewer ", id.viewer);
			event(Event::COPIED, id);
			break;

		case Action::LEND:
			if (_checks && !_copied_for(id))
				_stop("told to lend what was not copied for viewer ", id.viewer);

			_lent = _shown = id;
			log("lent to viewer ", id.viewer);
			break;

		case Action::NOTIFY: {
			bool sent = false;
			viewers.for_each([&] (Viewer const &viewer) {
				if (viewer.number == id.viewer && viewer.sigh.valid()) {
					Signal_transmitter(viewer.sigh).submit();
					sent = true;
				} });
			_notified = id;
			/*
			 * This replaces a time that was set before. An old one that rings anyway
			 * is about an old request, which the logic ignores. Do not discard it
			 * when the copy is freed: that may be done by the clock itself, which
			 * then waits for itself for ever.
			 */
			_time_up.schedule(Microseconds { Logic::logic_time_to_let_go_ms()*1000ull });
			log(sent ? "notice sent" : "nobody to notify");
			break;
		}

		case Action::FREE:
			if (!_obey_logic) {
				log("memory kept");
				break;
			}
			/*
			 * The session is still there but leads to nothing. Closing it is up
			 * to the file broker, which this program only stands in for.
			 */
			_lent = { };
			log("freeing");
			_copy.free();
			log("memory freed");
			event(Event::FREED, id);
			break;

		case Action::SHOW_REMOVED:
			_shown = { };
			log("user sees: removed");
			break;

		case Action::REFUSE:
			log("viewer ", id.viewer, " refused");
			break;

		case Action::NOTHING:
			break;
		}
	}
};


struct Lender::Session_component : Rpc_object<Rom_session>
{
	Shell &_shell;
	Viewer _viewer { _shell.viewers, _shell.new_viewer() };

	Session_component(Shell &shell) : _shell(shell) {
		_shell.event(Logic::Event::ASK, { _viewer.number, 0 }); }

	~Session_component() {
		_shell.event(Logic::Event::VIEWER_GONE, { _viewer.number, 0 }); }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(_shell.content(_viewer.number)); }

	void sigh(Signal_context_capability sigh) override { _viewer.sigh = sigh; }
};


/* lets in more than one viewer, so that the logic has to tell them apart */
struct Lender::Root : Root_component<Session_component>
{
	Shell &_shell;

	Root(Env &env, Allocator &alloc, Shell &shell)
	: Root_component(env.ep(), alloc), _shell(shell) { }

	Create_result _create_session(char const *) override {
		return _alloc_obj(_shell); }
};


/* makes something go wrong with the first lender while the file is lent */
struct Lender::Failure : Noncopyable
{
	using Way = String<16>;

	static constexpr uint64_t WHEN = 2'000'000;  /* microseconds */

	Env      &_env;
	Shell    &_shell;
	Way const _way;

	/* belongs to a server that will still be there when we are not */
	Attached_rom_dataspace _panel { _env, "panel" };

	bool const _first = !strcmp(_panel.local_addr<char const>(), "first", 5);

	void _handle_call() { log("called back"); }

	Signal_handler<Failure> _call_handler {
		_env.ep(), *this, &Failure::_handle_call };

	void _handle_failure(Duration)
	{
		if (!_first)
			return;

		log(_way);

		if (_way == "crashes") {
			static int * volatile nowhere = (int *)0x10;
			*nowhere = 1;
		}
		if (_way == "waits")
			Attached_ram_dataspace too_much { _env.ram(), _env.rm(), Copy::TOO_MUCH };

		Logic::Id const other { _shell._lent.viewer + 1, _shell._lent.request };

		if (_way == "lends")
			return _shell._carry_out(Logic::Action::LEND, other);

		if (_way == "copies")
			return _shell._carry_out(Logic::Action::COPY, other);

		for (;;) asm volatile ("pause");
	}

	Timer::One_shot_timeout<Failure> _failure;

	Failure(Env &env, Timer::Connection &timer, Shell &shell, Way const &way)
	:
		_env(env), _shell(shell), _way(way),
		_failure(timer, *this, &Failure::_handle_failure)
	{
		_panel.sigh(_call_handler);
		_failure.schedule(Microseconds { WHEN });
		log(_first ? "is the first" : "is a later one");
	}
};


struct Lender::Main
{
	/* times in microseconds, counted from the start of the lender */
	static constexpr uint64_t TAKE_BACK = 3'000'000,  /* the user takes it back  */
	                          OVER      = 6'500'000;  /* the test has seen enough */

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };
	Attached_rom_dataspace _token  { _env, "token"  };

	Timer::Connection _timer { _env };

	Copy        _copy  { _env, _token, _config.node().attribute_value(
	                     "copy_fails", Copy::Failure("no")) };
	Shell       _shell { _copy, _timer,
	                     _config.node().attribute_value("revoke", true),
	                     _config.node().attribute_value("to_anyone", false),
	                     _config.node().attribute_value("checks", true) };
	Sliced_heap _heap  { _env.ram(), _env.rm() };
	Root        _root  { _env, _heap, _shell };

	void _handle_take_back(Duration) { _shell.user_takes_back(); }
	void _handle_over     (Duration) { log("test over"); }

	Timer::One_shot_timeout<Main>
		_take_back { _timer, *this, &Main::_handle_take_back },
		_over      { _timer, *this, &Main::_handle_over      };

	Constructible<Failure> _failure { };

	Main(Env &env) : _env(env)
	{
		if (_config.node().has_attribute("fails"))
			_failure.construct(_env, _timer, _shell,
			                   _config.node().attribute_value("fails", Failure::Way()));

		_take_back.schedule(Microseconds { TAKE_BACK });
		_over     .schedule(Microseconds { OVER      });

		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Lender::Main main(env); }
