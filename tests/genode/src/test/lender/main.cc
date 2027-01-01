/*
 * Test program that lends one page of memory and takes it back.
 *
 * It plays the part the file broker will have in the proof of concept. When to
 * lend and when to free is decided by the Rust logic. This program is the shell
 * around it: it passes on what happens and does what it is told.
 *
 * It offers a ROM session. The page holds a text that is unique to the test
 * run, taken from the ROM module "token", and "first" or "later". The latter says
 * which lender wrote it, if it is started again. There is no file picker yet, so the
 * test plays a user who says yes at once and takes the file back after a while.
 *
 * Config: revoke="yes" frees the memory. revoke="no" disobeys the logic and
 *         keeps it. The latter is the twin that shows that the test can see a
 *         successful read.
 *         to_anyone="yes" disobeys in another way, and gives the memory to every
 *         viewer that has a session. It is the twin for the program "outsider".
 *
 *         seal="no" leaves out the step that makes the memory read-only for the
 *         viewer. It is the twin that shows that the test can see a change.
 *
 *         quick="yes" takes back the first three loans soon after they were lent,
 *         and never the fourth. It is for the program "visitor".
 *
 *         numbers="3" leaves numbers for only three viewers.
 *
 *         copy_fails="room" uses up the memory before the first copy.
 *         copy_fails="error" makes the first copy fail when it is half done.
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

	struct Case;
	struct Copy;
	struct Viewer;
	struct Shell;
	struct Session_component;
	struct Root;
	struct Failure;
	struct Main;
}


/* what to do for the test, from the config */
struct Lender::Case
{
	bool     const revoke, to_anyone, checks, quick;
	unsigned const numbers;

	Case(Node const &config)
	:
		revoke   (config.attribute_value("revoke",    true)),
		to_anyone(config.attribute_value("to_anyone", false)),
		checks   (config.attribute_value("checks",    true)),
		quick    (config.attribute_value("quick",     false)),
		numbers  (config.attribute_value("numbers",   ~0u))
	{ }
};


/* the memory that is lent. Does not exist until the logic asks for it */
struct Lender::Copy : Noncopyable
{
	static constexpr size_t SIZE = 4096;

	/* what must be left for everything else when the copy is made */
	static constexpr size_t SPARE_RAM = 64*1024, SPARE_CAPS = 8;

	enum class Made { YES, EXISTS, NO_ROOM, FAILED };

	using Failure  = String<8>;
	using Instance = String<8>;

	Env                          &_env;
	Attached_rom_dataspace const &_token;
	Failure                       _failure;   /* of the next copy */
	bool                   const  _seal;

	Instance instance { "first" };

	Constructible<Attached_ram_dataspace> _ram { }, _filling[256] { };

	Copy(Env &env, Attached_rom_dataspace const &token, Failure const &failure,
	     bool seal)
	: _env(env), _token(token), _failure(failure), _seal(seal) { }

	bool exists() const { return _ram.constructed(); }

	bool _room_for(size_t size) const
	{
		Pd_session::Stats const stats = _env.pd().stats();

		return stats.ram .avail().value >= size + SPARE_RAM
		    && stats.caps.avail().value >= SPARE_CAPS;
	}

	/* for the test: use up the memory until there is no room for a copy, or let go */
	void _fill(bool full)
	{
		for (auto &page : _filling)
			if (!full)
				page.destruct();
			else if (_room_for(SIZE))
				page.construct(_env.ram(), _env.rm(), SIZE);
	}

	/*
	 * If the answer is EXISTS, the copy that was there is not changed. A new one in
	 * its place would take the file from the viewer that has it. After NO_ROOM and
	 * FAILED there is no copy, and nothing is left of an unfinished one.
	 *
	 * That there is room must be checked first. When the memory is used up, Genode
	 * does not say no. It asks the parent for more and waits until it comes. Nobody
	 * would then get an answer from this program.
	 */
	Made make()
	{
		if (exists())
			return Made::EXISTS;

		Failure const failure = _failure;
		_failure = "no";
		_fill(failure == "room");

		if (!_room_for(SIZE))
			return Made::NO_ROOM;

		try {
			_ram.construct(_env.ram(), _env.rm(), SIZE);

			/*
			 * From now on the memory can only be attached for reading, whoever
			 * does it, and that cannot be undone. This program keeps the
			 * attachment it already has and can still fill it.
			 */
			if (_seal)
				_env.ram().seal(_ram->cap());

			if (failure == "error")
				throw Out_of_ram();
		}
		catch (...) {
			_ram.destruct();
			return Made::FAILED;
		}
		String<64> const text { Cstring(_token.local_addr<char const>(), 32), "-", instance };
		copy_cstring(_ram->local_addr<char>(), text.string(), text.length());
		return Made::YES;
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
	/* each one costs this program some work, and all share the same loan */
	static constexpr unsigned MAX_VIEWERS = 4;

	/* with quick="yes", when the user takes back each loan after it was lent */
	static constexpr unsigned QUICK_MS[] { 200, 100, 200 };

	Copy              &_copy;
	Timer::Connection &_timer;
	Case        const  _case;

	Logic::Loan _loan        { };
	unsigned    _last_viewer = ~0u - _case.numbers;
	unsigned    _loans       = 0;
	Logic::Id   _copied      { };   /* who the copy was made for             */
	Logic::Id   _lent        { };   /* who can get the copy, zeros if nobody */
	Logic::Id   _shown       { };   /* what the user sees and can click on   */
	Logic::Id   _notified    { };   /* what the clock is running for         */

	Viewer::Viewers viewers { };

	void _handle_time_up(Duration) { event(Logic::Event::TIME_UP, _notified); }

	Timer::One_shot_timeout<Shell> _time_up {
		_timer, *this, &Shell::_handle_time_up };

	void _handle_quick(Duration) { user_takes_back(); }

	Timer::One_shot_timeout<Shell> _quick {
		_timer, *this, &Shell::_handle_quick };

	Shell(Copy &copy, Timer::Connection &timer, Case const &c)
	: _copy(copy), _timer(timer), _case(c) { }

	/*
	 * A number for a new viewer, never the same twice. If there is none the viewer
	 * must be turned away, and 0 is returned.
	 */
	unsigned new_viewer()
	{
		unsigned here = 0;
		viewers.for_each([&] (Viewer const &) { here++; });

		if (here >= MAX_VIEWERS) {
			log("turned away: full");
			return 0;
		}
		if (_last_viewer == ~0u) {
			log("turned away: no numbers left");
			return 0;
		}
		return ++_last_viewer;
	}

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
		bool const allowed = _lent.viewer && (_lent.viewer == viewer || _case.to_anyone);
		return allowed ? _copy.cap() : Dataspace_capability();
	}

	/*
	 * Take back the file and never answer again, so that init starts this program
	 * once more, and the viewer with it. It must not exit instead. That was tried:
	 * init then starts this program again, but not the viewer.
	 */
	[[noreturn]] void _stop(auto &&... why)
	{
		_lent = _copied = { };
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
			if (!_case.checks)
				_copy.free();

			/* the viewer gets no reason, only a no */
			switch (_copy.make()) {
			case Copy::Made::YES:
				_copied = id;
				log("copied for viewer ", id.viewer);
				event(Event::COPIED, id);
				break;
			case Copy::Made::EXISTS:
				_stop("told to copy while there is a copy");
			case Copy::Made::NO_ROOM:
				log("no copy for viewer ", id.viewer, ": no room");
				event(Event::COPY_FAILED, id);
				break;
			case Copy::Made::FAILED:
				log("no copy for viewer ", id.viewer, ": failed");
				event(Event::COPY_FAILED, id);
				break;
			}
			break;

		case Action::LEND:
			if (_case.checks && !_copied_for(id))
				_stop("told to lend what was not copied for viewer ", id.viewer);

			_lent = _shown = id;
			log("lent to viewer ", id.viewer);

			if (_case.quick && _loans < sizeof(QUICK_MS)/sizeof(QUICK_MS[0]))
				_quick.schedule(Microseconds { QUICK_MS[_loans++]*1000ull });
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
			 * This replaces a time that was set before. Do not discard it when the copy
			 * is freed: that may be done by the clock itself, which then waits for
			 * itself for ever.
			 *
			 * An old ring that is waiting for its turn right now would be taken for the
			 * new one. Here that can hardly happen, because nothing waits in the middle
			 * of an event. The real broker does wait there, and has 'Clock' for this.
			 */
			_time_up.schedule(Microseconds { Logic::logic_time_to_let_go_ms()*1000ull });
			log(sent ? "notice sent" : "nobody to notify");
			break;
		}

		case Action::FREE:
			if (!_case.revoke) {
				log("memory kept");
				break;
			}
			/*
			 * The session is still there but leads to nothing. Closing it is up
			 * to the file broker, which this program only stands in for.
			 */
			_lent = _copied = { };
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
	Viewer _viewer;

	Session_component(Shell &shell, unsigned number)
	: _shell(shell), _viewer(shell.viewers, number) {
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

	Create_result _create_session(char const *) override
	{
		unsigned const number = _shell.new_viewer();
		if (!number)
			return Create_error::DENIED;

		return _alloc_obj(_shell, number);
	}
};


/* makes something go wrong with the first lender while the file is lent */
struct Lender::Failure : Noncopyable
{
	using Way = String<16>;

	static constexpr uint64_t WHEN     = 2'000'000;  /* microseconds */
	static constexpr size_t   TOO_MUCH = 1024*1024*1024;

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
			Attached_ram_dataspace too_much { _env.ram(), _env.rm(), TOO_MUCH };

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
		_shell._copy.instance = _first ? "first" : "later";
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
	                     "copy_fails", Copy::Failure("no")),
	                     _config.node().attribute_value("seal", true) };
	Shell       _shell { _copy, _timer, _config.node() };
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

		if (!_shell._case.quick)
			_take_back.schedule(Microseconds { TAKE_BACK });
		_over.schedule(Microseconds { OVER      });

		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Lender::Main main(env); }
