/*
 * Test program that is a new viewer again and again, and keeps what it once got.
 *
 * Config: visit="loans" borrows a file four times in a row, from a lender with
 *         quick="yes":
 *         1. Leaves just after the file was taken back, while the clock of the
 *            lender is still running.
 *         2. Stays until the file is gone. If the clock of the first loan rings now
 *            it goes too early.
 *         3. Changes its copy, and leaves like the first one.
 *         4. Keeps the file, which nobody takes back. It must not have changed, and
 *            the clock of the third loan must not take it.
 *         All the time it tries to attach the files that are gone. That a file can
 *         be attached before it is gone shows that the attempt works.
 *
 *         visit="crowd" opens one session after another, until it is turned away.
 *         Genode then stops this program, so it never says "done".
 *
 * It never asks to be told that a file is taken back.
 *
 * Rights: LOG, Timer, ROM "loan" from the lender.
 */

#include <base/attached_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/log.h>
#include <rom_session/connection.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>
#include <util/string.h>

namespace Visitor {

	using namespace Genode;

	struct Main;
}


struct Visitor::Main
{
	using Visit = String<8>;

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	Timer::Connection _timer { _env };

	Constructible<Rom_connection> _sessions[4] { };

	Dataspace_capability _files[4] { };   /* also those that are gone */

	bool _can_attach(Dataspace_capability const file)
	{
		using Local_rm = Local::Constrained_region_map;

		return _env.rm().attach(file, { .size       = 0,     .offset    = 0,
		                                .use_at     = false, .at        = 0,
		                                .executable = false, .writeable = true })
			.convert<bool>([] (Local_rm::Attachment &) { return true; },
			               [] (Local_rm::Error)        { return false; });
	}

	void _log_can_attach(unsigned n) {
		log("loan ", n, ": attach ", _can_attach(_files[n - 1]) ? "granted" : "denied"); }

	/* the session before this one is closed first */
	uint64_t _borrow(unsigned n)
	{
		_sessions[0].construct(_env, "loan");
		uint64_t const now = _timer.elapsed_ms();
		_files[n - 1] = _sessions[0]->dataspace();
		if (_files[n - 1].valid()) {
			Attached_dataspace const file { _env.rm(), _files[n - 1] };
			log("loan ", n, ": got ", Cstring(file.local_addr<char const>(), 48));
		} else
			log("loan ", n, ": got nothing");
		return now;
	}

	void _leave(unsigned n, uint64_t since)
	{
		_timer.msleep(300);
		_sessions[0].destruct();
		log("loan ", n, ": left after ", _timer.elapsed_ms() - since, " ms");
		_log_can_attach(n);
	}

	void _loans()
	{
		uint64_t since = _borrow(1);
		_log_can_attach(1);
		_leave(1, since);

		since = _borrow(2);
		while (_can_attach(_files[1]))
			_timer.msleep(10);
		log("loan 2: gone after ", _timer.elapsed_ms() - since, " ms");
		log("loan 2: asks again, ", _sessions[0]->dataspace().valid() ? "granted" : "denied");

		since = _borrow(3);
		{
			Attached_dataspace file { _env.rm(), _files[2] };
			copy_cstring(file.local_addr<char>(), "changed", 8);
			log("loan 3: is now ", Cstring(file.local_addr<char const>(), 48));
		}
		_leave(3, since);

		since = _borrow(4);
		unsigned tried = 0, old = 0;
		while (_timer.elapsed_ms() - since < 900) {
			tried++;
			for (unsigned n = 0; n < 3; n++)
				old += _can_attach(_files[n]);
			_timer.msleep(10);
		}
		log("old loans: attached ", old, " times, tried ", tried);
		_log_can_attach(4);
	}

	void _crowd()
	{
		/* the program "reader" comes first and has the file */
		_timer.msleep(1000);

		unsigned count = 0;
		auto open = [&] (unsigned i) {
			log("opens ", ++count);
			_sessions[i].construct(_env, "loan");
			log("opened ", count);
		};
		open(0);
		open(1);
		open(2);

		/* the place of one that leaves can be used again */
		_sessions[2].destruct();
		open(2);
		open(3);
	}

	Main(Env &env) : _env(env)
	{
		log("ready");
		if (_config.node().attribute_value("visit", Visit()) == "loans")
			_loans();
		else
			_crowd();
		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Visitor::Main main(env); }
