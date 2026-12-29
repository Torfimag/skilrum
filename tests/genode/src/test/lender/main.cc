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
 *
 * Rights: LOG, Timer, ROM "token".
 */

#include <base/attached_ram_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <root/component.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>
#include <util/string.h>

#include <logic.h>

namespace Lender {

	using namespace Genode;

	struct Copy;
	struct Shell;
	struct Session_component;
	struct Root;
	struct Main;
}


/* the memory that is lent */
struct Lender::Copy : Noncopyable
{
	static constexpr size_t SIZE = 4096;

	Constructible<Attached_ram_dataspace> _ram { };

	Copy(Env &env, Attached_rom_dataspace const &token)
	{
		_ram.construct(env.ram(), env.rm(), SIZE);
		copy_cstring(_ram->local_addr<char>(), token.local_addr<char const>(),
		             min(size_t(SIZE), token.size()));
	}

	Dataspace_capability cap() const
	{
		return _ram.constructed() ? Dataspace_capability(_ram->cap())
		                          : Dataspace_capability();
	}

	/* core removes the memory from every address space it is attached to */
	void free() { _ram.destruct(); }
};


/* does what the Rust logic decides, and nothing else */
struct Lender::Shell : Noncopyable
{
	static constexpr uint64_t TIME_TO_LET_GO = 500'000;  /* microseconds */

	Copy             &_copy;
	Timer::Connection &_timer;
	bool        const _obey_logic;

	Logic::Loan _loan    { };
	unsigned    _request = 0;
	bool        _lent    = false;

	Signal_context_capability sigh { };

	void _handle_time_up(Duration) { event(Logic::Event::TIME_UP, _request); }

	Timer::One_shot_timeout<Shell> _time_up {
		_timer, *this, &Shell::_handle_time_up };

	Shell(Copy &copy, Timer::Connection &timer, bool obey_logic)
	: _copy(copy), _timer(timer), _obey_logic(obey_logic) { }

	void event(Logic::Event event, unsigned request = 0)
	{
		Logic::Step const step = Logic::logic_loan_step(_loan, event, request);
		_loan = step.loan;
		_carry_out(step);
	}

	/* what the client may have right now */
	Dataspace_capability content() const {
		return _lent ? _copy.cap() : Dataspace_capability(); }

	void _carry_out(Logic::Step const &step)
	{
		using Logic::Action;

		switch (step.action) {

		case Action::OPEN_PICKER:
			_request = step.request;
			log("asked, request ", _request);

			/* an answer to another request must not count */
			event(Logic::Event::CONFIRM, _request + 1);
			log(_lent ? "wrong answer accepted" : "wrong answer ignored");

			event(Logic::Event::CONFIRM, _request);
			break;

		case Action::LEND:
			_lent = true;
			log("lent");
			break;

		case Action::NOTIFY:
			if (sigh.valid()) Signal_transmitter(sigh).submit();
			_time_up.schedule(Microseconds { TIME_TO_LET_GO });
			log("notice sent");
			break;

		case Action::FREE:
			if (_obey_logic) {
				_lent = false;
				_copy.free();
				log("memory freed");
			} else {
				log("memory kept");
			}
			break;

		case Action::REFUSE:
		case Action::CLOSE_PICKER:
			_lent = false;
			break;

		case Action::NOTHING:
			break;
		}
	}
};


struct Lender::Session_component : Rpc_object<Rom_session>
{
	Shell &_shell;

	Session_component(Shell &shell) : _shell(shell) { }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(_shell.content()); }

	void sigh(Signal_context_capability sigh) override { _shell.sigh = sigh; }
};


struct Lender::Root : Root_component<Session_component, Single_client>
{
	Shell &_shell;

	Root(Env &env, Allocator &alloc, Shell &shell)
	: Root_component(env.ep(), alloc), _shell(shell) { }

	Create_result _create_session(char const *) override
	{
		_shell.event(Logic::Event::ASK);
		return _alloc_obj(_shell);
	}

	void _destroy_session(Session_component &session) override
	{
		_shell.event(Logic::Event::VIEWER_GONE);
		_shell.sigh = { };
		Root_component::_destroy_session(session);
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

	Copy        _copy  { _env, _token };
	Shell       _shell { _copy, _timer, _config.node().attribute_value("revoke", true) };
	Sliced_heap _heap  { _env.ram(), _env.rm() };
	Root        _root  { _env, _heap, _shell };

	void _handle_take_back(Duration) { _shell.event(Logic::Event::TAKE_BACK); }
	void _handle_over     (Duration) { log("test over"); }

	Timer::One_shot_timeout<Main>
		_take_back { _timer, *this, &Main::_handle_take_back },
		_over      { _timer, *this, &Main::_handle_over      };

	Main(Env &env) : _env(env)
	{
		_take_back.schedule(Microseconds { TAKE_BACK });
		_over     .schedule(Microseconds { OVER      });

		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Lender::Main main(env); }
