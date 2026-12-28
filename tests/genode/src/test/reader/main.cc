/*
 * Test program that reads borrowed memory again and again.
 *
 * It plays the part the document viewer will have in the proof of concept.
 *
 * Config: obey="no"  ignores the request to let go and keeps reading, like a
 *                    viewer that an attacker has taken over.
 *         obey="yes" lets go when it is told to and carries on without the file.
 *
 * Each read gives two lines, one before and one after. Without the first line
 * a read made before the memory was freed could be mistaken for a later one,
 * because the program may be interrupted between reading and writing its line.
 *
 * Rights: LOG, Timer, ROM "loan" from the lender.
 */

#include <base/attached_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/log.h>
#include <rom_session/connection.h>
#include <timer_session/connection.h>
#include <util/string.h>

namespace Reader {

	using namespace Genode;

	struct Main;
}


struct Reader::Main
{
	static constexpr uint64_t PERIOD = 100'000;  /* microseconds */

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	bool const _obey = _config.node().attribute_value("obey", false);

	Rom_connection _rom { _env, "loan" };

	Constructible<Attached_dataspace> _loan { };

	Timer::Connection _timer { _env };

	unsigned _count = 0;

	void _handle_notice()
	{
		if (!_obey) {
			log("notice ignored");
			return;
		}
		_loan.destruct();
		log("let go");
	}

	Signal_handler<Main> _notice_handler {
		_env.ep(), *this, &Main::_handle_notice };

	void _handle_period(Duration)
	{
		_count++;

		if (!_loan.constructed()) {
			log("alive ", _count);
			return;
		}

		log("reads ", _count);

		/* 'volatile' makes sure that every byte is fetched from memory now */
		char text[33] { };
		char const volatile * const from = _loan->local_addr<char const volatile>();
		for (unsigned i = 0; i < sizeof(text) - 1; i++)
			text[i] = from[i];

		log("got ", _count, " ", Cstring(text, sizeof(text) - 1));
	}

	Timer::Periodic_timeout<Main> _period {
		_timer, *this, &Main::_handle_period, Microseconds { PERIOD } };

	Main(Env &env) : _env(env)
	{
		_loan.construct(_env.rm(), _rom.dataspace());
		_rom.sigh(_notice_handler);
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Reader::Main main(env); }
