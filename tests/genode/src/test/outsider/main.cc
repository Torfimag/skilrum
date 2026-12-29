/*
 * Test program that tries to get a file that was lent to another viewer.
 *
 * It asks the same lender as the program "reader" does, but a second later, when
 * the reader already has the file. Then it goes away again, which must not take
 * the file from the reader.
 *
 * Rights: LOG, Timer, ROM "loan" from the lender.
 */

#include <base/attached_dataspace.h>
#include <base/component.h>
#include <base/log.h>
#include <rom_session/connection.h>
#include <timer_session/connection.h>
#include <util/string.h>

namespace Outsider {

	using namespace Genode;

	struct Main;
}


struct Outsider::Main
{
	Env &_env;

	Timer::Connection _timer { _env };

	void _try_to_read()
	{
		Rom_connection rom { _env, "loan" };

		Dataspace_capability const file = rom.dataspace();
		if (!file.valid()) {
			log("got nothing");
			return;
		}
		Attached_dataspace const attached { _env.rm(), file };
		log("got ", Cstring(attached.local_addr<char const>(), 32));
	}

	void _handle_start(Duration)
	{
		_try_to_read();
		log("left");
	}

	Timer::One_shot_timeout<Main> _start {
		_timer, *this, &Main::_handle_start };

	Main(Env &env) : _env(env)
	{
		_start.schedule(Microseconds { 1'000'000 });
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Outsider::Main main(env); }
