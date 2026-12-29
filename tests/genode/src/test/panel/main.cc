/*
 * Test program that outlives its client and calls back to a session that is dead.
 *
 * It plays a file picker that was built the wrong way round: a server that the
 * lender connects to. Genode's init starts a client again together with its
 * server, but not the other way. So this program still remembers the first lender
 * when the second one comes.
 *
 * It offers a ROM session and signals to it four times a second:
 * - to the first session, as long as there is only one, and for two seconds after
 *   the second one was opened. Nobody must hear that.
 * - then to the second one, which must hear it.
 *
 * The ROM says "first" in the first session and "later" in all others. That is how
 * the lender knows which one it is, since it remembers nothing itself.
 *
 * Rights: LOG, Timer.
 */

#include <base/attached_ram_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <root/component.h>
#include <rom_session/rom_session.h>
#include <timer_session/connection.h>
#include <util/string.h>

namespace Panel {

	using namespace Genode;

	struct Sessions;
	struct Session_component;
	struct Root;
	struct Main;
}


/* what is remembered, also when a session is closed */
struct Panel::Sessions
{
	static constexpr unsigned MAX = 2;

	Signal_context_capability sigh[MAX] { };

	unsigned opened = 0;
};


struct Panel::Session_component : Rpc_object<Rom_session>
{
	Sessions &_sessions;

	unsigned const _number;   /* from 0 */

	Attached_ram_dataspace _text;

	Session_component(Env &env, Sessions &sessions)
	:
		_sessions(sessions), _number(sessions.opened++),
		_text(env.ram(), env.rm(), 4096)
	{
		copy_cstring(_text.local_addr<char>(), _number ? "later" : "first", 6);
		log("session ", _number + 1, " opened");
	}

	~Session_component() { log("session ", _number + 1, " closed"); }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(Dataspace_capability(_text.cap())); }

	void sigh(Signal_context_capability sigh) override
	{
		if (_number < Sessions::MAX)
			_sessions.sigh[_number] = sigh;
	}
};


struct Panel::Root : Root_component<Session_component>
{
	Env      &_env;
	Sessions &_sessions;

	Root(Env &env, Allocator &alloc, Sessions &sessions)
	: Root_component(env.ep(), alloc), _env(env), _sessions(sessions) { }

	Create_result _create_session(char const *) override {
		return _alloc_obj(_env, _sessions); }
};


struct Panel::Main
{
	static constexpr uint64_t PERIOD = 250'000;  /* microseconds */

	/* counted in periods */
	static constexpr unsigned CALL_THE_DEAD = 8, OVER = 32;

	Env &_env;

	Sessions    _sessions { };
	Sliced_heap _heap { _env.ram(), _env.rm() };
	Root        _root { _env, _heap, _sessions };

	Timer::Connection _timer { _env };

	unsigned _periods = 0, _with_two = 0;

	void _handle_period(Duration)
	{
		if (++_periods == OVER)
			log("test over");

		if (_sessions.opened > 1)
			_with_two++;

		unsigned const number = _with_two > CALL_THE_DEAD ? 1 : 0;

		if (_sessions.opened > number) {
			log("calls session ", number + 1);
			Signal_transmitter(_sessions.sigh[number]).submit();
		}
	}

	Timer::Periodic_timeout<Main> _period {
		_timer, *this, &Main::_handle_period, Microseconds { PERIOD } };

	Main(Env &env) : _env(env)
	{
		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Panel::Main main(env); }
