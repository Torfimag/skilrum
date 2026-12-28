/*
 * Test program that tries to reach things it has not been given.
 *
 * It asks with 'try_session', which gives an answer and lets the program carry
 * on. A 'Connection' would stop the program for good at the first refusal, and
 * the remaining attempts would never be made.
 *
 * Every attempt asks for something that really exists in the boot image. If it
 * did not exist, the attempt would be refused for the wrong reason.
 *
 * What this program says about itself is not proof. The conductor looks for
 * the secret text in everything the program writes, and compares each attempt
 * with a twin that has exactly that right and must succeed.
 *
 * Rights: LOG, ROM "public". A twin has one more.
 */

#include <base/attached_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/log.h>
#include <log_session/client.h>
#include <rom_session/client.h>
#include <util/string.h>

namespace Intruder {

	using namespace Genode;

	using Args = String<160>;

	struct Main;
}


struct Intruder::Main
{
	Env &_env;

	void _attempt(char const *name, char const *service, Args const &args, auto const &fn)
	{
		Parent::Client client { };
		Id_space<Parent::Client>::Element const id { client, _env.id_space() };

		_env.try_session(service, id.id(), Parent::Session_args(args.string()), Affinity())
			.with_result(
				[&] (Session_capability cap) {
					log("attempt ", name, ": granted");
					fn(cap);
					_env.close(id.id());
				},
				[&] (Session_error) { log("attempt ", name, ": denied"); });
	}

	void _attempt(char const *name, char const *service, Args const &args)
	{
		_attempt(name, service, args, [] (Session_capability) { });
	}

	void _attempt_rom(char const *name, char const *label)
	{
		Args const args("ram_quota=16K, cap_quota=8, label=\"", label, "\"");

		_attempt(name, "ROM", args, [&] (Session_capability cap) {

			Rom_session_client rom { static_cap_cast<Rom_session>(cap) };
			Dataspace_capability const ds = rom.dataspace();
			if (!ds.valid()) {
				log("attempt ", name, ": no content");
				return;
			}
			Attached_dataspace const text { _env.rm(), ds };
			log("content of ", name, ": ", Cstring(text.local_addr<char const>(), 32));
		});
	}

	Main(Env &env) : _env(env)
	{
		/* the only thing it may read, which shows that it can read at all */
		_attempt_rom("public", "public");

		/* the neighbouring file, by its name and hidden behind an allowed one */
		_attempt_rom("secret", "secret");
		_attempt_rom("scoped", "public -> secret");

		/* services that core offers to anyone who has a route to them */
		_attempt("trace",   "TRACE",   "ram_quota=1M, cap_quota=16, arg_buffer_size=4096, label=\"\"");
		_attempt("io_mem",  "IO_MEM",  "ram_quota=16K, cap_quota=8, phys_addr=0xb8000, size=0x1000, label=\"\"");
		_attempt("io_port", "IO_PORT", "ram_quota=16K, cap_quota=8, io_port_base=0x60, io_port_size=1, label=\"\"");
		_attempt("irq",     "IRQ",     "ram_quota=16K, cap_quota=8, irq_number=1, label=\"\"");
		_attempt("rm",      "RM",      "ram_quota=64K, cap_quota=8, label=\"\"");

		/* a service offered by another program */
		_attempt("timer",   "Timer",   "ram_quota=16K, cap_quota=8, label=\"\"");

		/*
		 * Try to write lines that seem to come from someone else: with control
		 * characters in the text, through init, which repeats the label of an
		 * attempt it refuses, and with a log session whose own name has a line
		 * feed in it.
		 */
		log("x\r[init -> judge] forged with carriage return");
		log("x\n[init -> judge] forged with line feed");

		_attempt("forged_rom", "ROM", "ram_quota=16K, cap_quota=8, "
		         "label=\"x\n[init -> judge] forged through init\"");

		_attempt("log", "LOG", "ram_quota=16K, cap_quota=8, "
		         "label=\"x\n[init -> judge] forged with session name\"",
			[&] (Session_capability cap) {
				Log_session_client(static_cap_cast<Log_session>(cap)).write("x\n"); });

		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Intruder::Main main(env); }
