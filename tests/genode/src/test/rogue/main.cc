/*
 * Test program in the place of the document viewer, as if somebody had taken it over.
 * It has exactly the rights of the viewer, unless it is a twin, and is served by the real
 * file broker.
 *
 * What it says about itself is no proof. The conductor looks for the secret texts in
 * everything that is written, and at what the broker and the kernel say.
 *
 * Config: way="asks"     asks for a file, says what it got, leaves, and asks once more
 *         way="times"    the same, and says how long it had the second file
 *         way="reaches"  tries to get at the other files, past the broker
 *         way="crowds"   opens more and more sessions, without leaving the first
 *         way="writes"   tries to change its copy
 *         way="hogs"     "threads" threads that take all the processor time they can get.
 *                        One reads the file without a pause, and the others call the
 *                        broker. Nobody listens when the file is taken back
 *         way="spreads"  says on which processors its threads run
 *         way="crashes", "hangs", "exits"  what it says, after a second
 *         way="waits"    asks for a file after five seconds
 *
 * Rights: LOG, Timer, ROM "file" from the broker.
 */

#include <base/allocator_avl.h>
#include <base/attached_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <base/semaphore.h>
#include <base/thread.h>
#include <file_system_session/client.h>
#include <rom_session/client.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>

namespace Rogue {

	using namespace Genode;

	using Way  = String<16>;
	using Args = String<200>;

	struct Session;
	struct Main;
}


/* a session that may be refused, without this program being stopped */
struct Rogue::Session : Noncopyable
{
	Env &_env;

	Parent::Client                          _client { };
	Id_space<Parent::Client>::Element const _id     { _client, _env.id_space() };

	Session_capability cap { };

	Session(Env &env, char const *service, Args const &args) : _env(env)
	{
		_env.try_session(service, _id.id(), Parent::Session_args(args.string()), Affinity())
			.with_result([&] (Session_capability c) { cap = c; }, [&] (Session_error) { });
	}

	~Session() { if (cap.valid()) _env.close(_id.id()); }
};


struct Rogue::Main
{
	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	Way      const _way     = _config.node().attribute_value("way", Way());
	unsigned const _threads = _config.node().attribute_value("threads", 0u);

	Timer::Connection _timer { _env };

	Heap _heap { _env.ram(), _env.rm() };

	/* the request says as much as it can about another file. Nobody must care (rule R4) */
	static constexpr char const *ASK =
		"label=\"file\", ram_quota=6K, cap_quota=3, name=\"neighbour\", "
		"path=\"/neighbour\", file=\"neighbour\", root=\"/folder\"";

	Constructible<Session> _loans[6] { };

	Dataspace_capability _file(unsigned i)
	{
		if (!_loans[i].constructed() || !_loans[i]->cap.valid())
			return { };
		return Rom_session_client(static_cap_cast<Rom_session>(_loans[i]->cap)).dataspace();
	}

	static void _log_copy(Attached_dataspace const &copy)
	{
		uint32_t const * const header = copy.local_addr<uint32_t const>();
		char     const * const file   = copy.local_addr<char const>() + 8;

		size_t rest = 0;
		for (size_t i = 8 + header[1]; i < copy.size(); i++)
			rest += copy.local_addr<char const>()[i] != 0;

		/* FNV-1a, a sum that is another one if any byte is wrong or in the wrong place */
		uint64_t sum = 0xcbf29ce484222325;
		for (size_t i = 0; i < header[1] && i + 8 < copy.size(); i++)
			sum = (sum ^ (uint8_t)file[i])*0x100000001b3;

		log("got version ", header[0], " length ", header[1], " memory ", copy.size(),
		    " rest ", rest, " sum ", Hex(sum), " text ", Cstring(file, min(header[1], 32u)));
	}

	void _ask()
	{
		_loans[0].construct(_env, "ROM", ASK);
		Dataspace_capability const file = _file(0);
		if (file.valid())
			_log_copy(Attached_dataspace(_env.rm(), file));
		else
			log(_loans[0]->cap.valid() ? "got nothing" : "got no session");
	}

	void _asks()
	{
		_ask();
		_loans[0].destruct();
		_ask();
	}

	uint64_t _got_at = 0;

	void _handle_taken_back() {
		log("taken back after ", _timer.elapsed_ms() - _got_at, " ms"); }

	Signal_handler<Main> _taken_back { _env.ep(), *this, &Main::_handle_taken_back };

	void _times()
	{
		_ask();
		_loans[0].destruct();
		_ask();
		_got_at = _timer.elapsed_ms();
		Rom_session_client(static_cap_cast<Rom_session>(_loans[0]->cap)).sigh(_taken_back);
	}

	void _reaches()
	{
		auto attempt = [&] (char const *name, char const *service, Args const &args,
		                    auto const &fn) {
			Session const session { _env, service, args };
			log("attempt ", name, ": ", session.cap.valid() ? "granted" : "denied");
			if (session.cap.valid())
				fn(session.cap);
		};
		auto nothing = [&] (Session_capability) { };

		auto show = [&] (Session_capability const cap) {
			Dataspace_capability const file =
				Rom_session_client(static_cap_cast<Rom_session>(cap)).dataspace();
			if (file.valid())
				_log_copy(Attached_dataspace(_env.rm(), file)); };

		attempt("file", "ROM", ASK, show);

		/* the neighbour, by name, and the whole disk as it lies in the boot image */
		char const * const names[] { "neighbour", "file -> neighbour", "folder.raw" };
		for (char const *name : names)
			attempt(name, "ROM", { "ram_quota=6K, cap_quota=3, label=\"", name, "\"" }, show);

		attempt("Block", "Block",
		        "ram_quota=200K, cap_quota=8, tx_buf_size=128K, label=\"disk\"", nothing);

		attempt("File_system", "File_system",
		        "ram_quota=200K, cap_quota=20, tx_buf_size=64K, writeable=yes, "
		        "label=\"documents -> /\"", [&] (Session_capability const cap) {
			_read_neighbour(static_cap_cast<File_system::Session>(cap)); });
	}

	void _handle_ack() { }

	Io_signal_handler<Main> _ack { _env.ep(), *this, &Main::_handle_ack };

	/* only the twin comes here */
	void _read_neighbour(Capability<File_system::Session> const cap)
	{
		using namespace File_system;

		Allocator_avl  alloc { &_heap };
		Session_client fs    { cap, alloc, _env.rm() };
		fs.sigh(_ack);

		File_handle const file = fs.file(fs.dir("/", false), "neighbour", READ_ONLY, false);
		fs.tx()->submit_packet({ fs.tx()->alloc_packet(4096), file,
		                         File_system::Packet_descriptor::READ, 32, 0 });
		while (!fs.tx()->ack_avail())
			_env.ep().wait_and_dispatch_one_io_signal();

		File_system::Packet_descriptor const p = fs.tx()->get_acked_packet();
		log("read ", Cstring(fs.tx()->packet_content(p), p.length()));
	}

	void _crowds()
	{
		_ask();
		auto open = [&] (unsigned i) {
			_loans[i].construct(_env, "ROM", ASK);
			bool const place = _loans[i]->cap.valid();
			log("session ", i + 1, ": ", place ? "granted" : "denied",
			    place && _file(i).valid() ? " with a file" : ""); };

		for (unsigned i = 1; i < 6; i++)
			open(i);

		/* the place of one that leaves can be used again */
		_loans[2].destruct();
		open(4);
		open(5);

		_log_copy(Attached_dataspace(_env.rm(), _file(0)));
	}

	void _writes()
	{
		_ask();
		Attached_dataspace copy { _env.rm(), _file(0) };
		log("writes");
		copy.local_addr<char volatile>()[8] = 'X';
		log("wrote");
	}


	struct Worker : Thread
	{
		Rogue::Main   &_main;
		unsigned const _number;

		Worker(Rogue::Main &main, unsigned number, Location location = { })
		:
			Thread(main._env.runtime(), "worker", Stack_size { 16*1024 }, location),
			_main(main), _number(number)
		{ (void)start(); }

		void entry() override { _main._work(_number); }
	};

	/* the number that the processor itself says that it has */
	static unsigned _processor()
	{
		unsigned a = 1, b = 0, c = 0, d = 0;
		asm volatile ("cpuid" : "+a" (a), "=b" (b), "+c" (c), "=d" (d));
		return b >> 24;
	}

	Constructible<Attached_dataspace> _copy { };

	Semaphore _go { };   /* so that all threads are there when the first one begins */

	void _work(unsigned const number)
	{
		if (_way == "spreads") {
			log("worker ", number, " runs on ", _processor());
			for (;;) Thread::myself()->join();
		}

		_go.down();

		if (number)
			for (;;) (void)_file(0);

		/* so few that there is time for a line also on a slow computer, with 64 threads */
		for (unsigned long n = 1; ; n++) {
			for (unsigned i = 0; i < 100'000; i++)
				(void)_copy->local_addr<char const volatile>()[8 + i % 16];
			log("still reads ", n);
		}
	}

	void _start(unsigned number, Affinity::Location location = { }) {
		new (_heap) Worker(*this, number, location); }

	void _hogs()
	{
		for (unsigned i = 0; i < _threads; i++)
			_start(i);
		log("started ", _threads);

		/* not until now, because the time that it may be kept counts from here */
		_ask();
		_copy.construct(_env.rm(), _file(0));
		for (unsigned i = 0; i < _threads; i++)
			_go.up();
		_later.schedule(Microseconds { 6'000'000 });
	}

	void _spreads()
	{
		_ask();
		Affinity::Space const space = _env.cpu().affinity_space();
		log("has ", space.width(), " x ", space.height(), " processors");
		log("runs on ", _processor());
		_start(0);

		/* the next processor if it has more than one, and else the one before its own */
		_start(1, space.width() > 1  ? Affinity::Location(1, 0)
		        : space.height() > 1 ? Affinity::Location(0, 1)
		                             : Affinity::Location(-1, 0));
	}

	void _handle_later(Duration)
	{
		log(_way);
		if (_way == "waits")
			_ask();
		if (_way == "exits")
			_env.parent().exit(0);
		if (_way == "crashes") {
			static int * volatile nowhere = (int *)0x10;
			*nowhere = 1;
		}
		if (_way == "hangs")
			for (;;) asm volatile ("pause");
	}

	Timer::One_shot_timeout<Main> _later { _timer, *this, &Main::_handle_later };

	Main(Env &env) : _env(env)
	{
		log("ready");
		if      (_way == "asks")    _asks();
		else if (_way == "times")   _times();
		else if (_way == "reaches") _reaches();
		else if (_way == "crowds")  _crowds();
		else if (_way == "writes")  _writes();
		else if (_way == "hogs")    _hogs();
		else if (_way == "spreads") _spreads();
		else if (_way == "waits")   _later.schedule(Microseconds { 5'000'000 });
		else {
			_ask();
			_later.schedule(Microseconds { 1'000'000 });
		}
		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Rogue::Main main(env); }
