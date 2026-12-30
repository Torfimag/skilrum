/*
 * Test program that takes the place of the document viewer at its font server. It
 * tries to change things there.
 *
 * What it says about itself is no proof, but neither has it any reason to lie: it is
 * ours. The twin gets a server that allows all of it, and must succeed.
 *
 * Config: fonts="..."  the folder with fonts, as seen from the top of the session
 *
 * Rights: LOG, File_system "font" from the font server.
 */

#include <base/allocator_avl.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <file_system_session/client.h>

namespace Scribbler {

	using namespace Genode;

	using Path = String<128>;

	struct Main;
}


struct Scribbler::Main
{
	Env &_env;

	Heap _heap { _env.ram(), _env.rm() };

	Attached_rom_dataspace _config { _env, "config" };

	Path const _fonts = _config.node().attribute_value("fonts", Path());

	void _attempt(char const *name, auto const &fn)
	{
		bool granted = false;
		try { fn(); granted = true; } catch (...) { }
		log("attempt ", name, ": ", granted ? "granted" : "denied");
	}

	void _try_everything(File_system::Session &fs)
	{
		using namespace File_system;

		auto file = [&] (Path const &dir, char const *name, Mode mode, bool create) {
			fs.file(fs.dir(dir.string(), false), name, mode, create); };

		Path const font(_fonts, "/text/regular");

		/* the only thing it needs, which shows that it can do anything at all */
		_attempt("read",   [&] { file(font, "height", READ_ONLY,  false); });

		_attempt("write",  [&] { file(font, "height", WRITE_ONLY, false); });
		_attempt("create", [&] { file("/", "new",     WRITE_ONLY, true); });
		_attempt("folder", [&] { fs.dir("/more", true); });
		_attempt("delete", [&] { fs.unlink(fs.dir("/", false), "new"); });
	}

	Main(Env &env) : _env(env)
	{
		/* a 'Connection' would stop this program if it was refused */
		Parent::Session_args const args("ram_quota=128K, cap_quota=20, tx_buf_size=16K, "
		                                "writeable=yes, label=\"font -> /\"");
		Parent::Client client { };
		Id_space<Parent::Client>::Element const id { client, _env.id_space() };

		_env.try_session("File_system", id.id(), args, Affinity()).with_result(
			[&] (Session_capability cap) {
				Allocator_avl alloc { &_heap };
				File_system::Session_client fs {
					static_cap_cast<File_system::Session>(cap), alloc, _env.rm() };
				_try_everything(fs);
			},
			[&] (Session_error) { log("no session"); });

		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Scribbler::Main main(env); }
