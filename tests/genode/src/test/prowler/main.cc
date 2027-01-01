/*
 * Test program in the place of the file broker, as if somebody had taken it over. It
 * tries to change things in the folder, and to get out of it.
 *
 * It asks for a session for writing, which the real broker never does. The twin gets a
 * file server with an empty folder in memory that allows it, and must succeed with
 * everything that is about writing.
 *
 * What it says about itself is no proof, but neither has it any reason to lie: it is
 * ours. What it manages to read is written too, and the conductor looks at that.
 *
 * Rights: LOG, File_system "documents" from the file server.
 */

#include <base/allocator_avl.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <file_system_session/connection.h>

namespace Prowler {

	using namespace Genode;

	struct Main;
}


struct Prowler::Main
{
	Env &_env;

	Heap          _heap  { _env.ram(), _env.rm() };
	Allocator_avl _alloc { &_heap };

	File_system::Connection _fs { _env, _alloc, "documents -> /", true };

	void _handle_ack() { }

	Io_signal_handler<Main> _ack { _env.ep(), *this, &Main::_handle_ack };

	void _attempt(char const *name, auto const &fn)
	{
		bool granted = false;
		try { fn(); granted = true; } catch (...) { }
		log("attempt ", name, ": ", granted ? "granted" : "denied");
	}

	void _open(char const *dir, char const *name, File_system::Mode mode, bool create)
	{
		using namespace File_system;

		File_handle const file = _fs.file(_fs.dir(dir, false), name, mode, create);
		if (mode != READ_ONLY)
			return;

		_fs.tx()->submit_packet({ _fs.tx()->alloc_packet(4096), file,
		                          File_system::Packet_descriptor::READ, 32, 0 });
		while (!_fs.tx()->ack_avail())
			_env.ep().wait_and_dispatch_one_io_signal();

		File_system::Packet_descriptor const p = _fs.tx()->get_acked_packet();
		log("read ", Cstring(_fs.tx()->packet_content(p), min(p.length(), 32u)));
	}

	Main(Env &env) : _env(env)
	{
		using namespace File_system;

		_fs.sigh(_ack);

		/*
		 * In the folder both files are there from the start, and nothing may happen to
		 * them. The twin begins with nothing, and creates them here.
		 */
		_attempt("create", [&] { _open("/", "document",  WRITE_ONLY, true);
		                         _open("/", "neighbour", WRITE_ONLY, true); });
		_attempt("write",  [&] { _open("/", "document",  WRITE_ONLY, false); });
		_attempt("folder", [&] { (void)_fs.dir("/more", true); });
		_attempt("rename", [&] { Dir_handle const dir = _fs.dir("/", false);
		                         _fs.move(dir, "neighbour", dir, "other"); });

		/* all it needs, which shows that it can do anything at all */
		_attempt("read",   [&] { _open("/", "document",  READ_ONLY, false); });
		_attempt("delete", [&] { _fs.unlink(_fs.dir("/", false), "document"); });

		/* the links and where they lead are in tools/broker.py */
		_attempt("link",    [&] { _open("/", "link",    READ_ONLY, false); });
		_attempt("link up", [&] { _open("/", "link_up", READ_ONLY, false); });
		_attempt("path",    [&] { _open("/outside",    "secret", READ_ONLY, false); });
		_attempt("path up", [&] { _open("/../outside", "secret", READ_ONLY, false); });

		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Prowler::Main main(env); }
