/*
 * Test program that reads borrowed memory again and again.
 *
 * It plays the part the document viewer will have in the proof of concept.
 *
 * Config: obey="no"  ignores the request to let go and keeps reading, like a
 *                    viewer that an attacker has taken over.
 *         obey="yes" lets go when it is told to and carries on without the file.
 *         pause="no" reads without a pause from the moment it is told to let go.
 *                    On a processor core of its own it is then surely reading
 *                    when the memory is freed.
 *         listens="no" never asks to be told, so nobody can tell it to let go.
 *         writes="first" tries to change the file before it has read it, and
 *         writes="later" after five reads. The file is lent for reading, so the
 *         kernel must stop this program there.
 *
 * If it is not granted a file it lives on without one.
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

	static constexpr unsigned LATER = 5;  /* reads */

	using Writes = String<8>;

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	bool const _obey  = _config.node().attribute_value("obey", false);
	bool const _pause = _config.node().attribute_value("pause", true);

	Writes const _writes = _config.node().attribute_value("writes", Writes("no"));

	Rom_connection _rom { _env, "loan" };

	Constructible<Attached_dataspace> _loan { };

	Timer::Connection _timer { _env };

	unsigned _count = 0;

	void _read(unsigned times)
	{
		_count++;

		log("reads ", _count);

		/*
		 * 'volatile' makes sure that every byte is fetched from memory now, and not
		 * left out by the compiler. It protects nothing. What makes a read fail when
		 * the file is gone is the kernel.
		 */
		char text[49] { };
		char const volatile * const from = _loan->local_addr<char const volatile>();
		for (unsigned n = 0; n < times; n++)
			for (unsigned i = 0; i < sizeof(text) - 1; i++)
				text[i] = from[i];

		log("got ", _count, " ", Cstring(text, sizeof(text) - 1));
	}

	void _write()
	{
		log("writes");
		*_loan->local_addr<char volatile>() = 'X';
		log("wrote");
	}

	bool _time_to_write() const
	{
		return (_writes == "first" && _count == 0)
		    || (_writes == "later" && _count == LATER);
	}

	void _handle_notice()
	{
		if (_obey) {
			_loan.destruct();
			log("let go");
			return;
		}
		log("notice ignored");
		while (!_pause)
			_read(100'000);
	}

	Signal_handler<Main> _notice_handler {
		_env.ep(), *this, &Main::_handle_notice };

	void _handle_period(Duration)
	{
		if (_loan.constructed()) {
			if (_time_to_write())
				_write();
			_read(1);
			return;
		}
		_count++;
		log("alive ", _count);
	}

	Timer::Periodic_timeout<Main> _period {
		_timer, *this, &Main::_handle_period, Microseconds { PERIOD } };

	Main(Env &env) : _env(env)
	{
		Dataspace_capability const file = _rom.dataspace();
		if (file.valid())
			_loan.construct(_env.rm(), file);
		else
			log("not granted");

		if (_config.node().attribute_value("listens", true))
			_rom.sigh(_notice_handler);

		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Reader::Main main(env); }
