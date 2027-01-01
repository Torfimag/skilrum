/*
 * The file broker. Lends a copy of one file to one viewer, and takes it back.
 *
 * This program is trusted, and has to be read line by line. It is in four parts:
 *
 *   main.cc    the sessions with the viewers
 *   shell.h    does what the logic decides
 *   folder.h   reads from the folder
 *   copy.h     the memory that is lent
 *
 * What to lend, to whom and for how long is decided by the Rust code in logic/. What the
 * viewers and this program may expect from each other is written in docs/kontrakt.md.
 *
 * There is no file picker yet (P3.1). Until then the file always has the same name, and
 * the user is a clock: yes at once, and taken back after a while.
 *
 * May:     read the folder, and use a clock.
 * May not: change anything in the folder, show anything, or reach anything else.
 * Offers:  ROM. To open a session is to ask for a file.
 * Config:  take_back_after_ms="..." when to take a file back, counted from when it was
 *          lent. 0 is never, and so is no config. Nothing in the config can give a right.
 * Manual:  docs/manual/broker.md
 */

#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <rom_session/rom_session.h>
#include <root/component.h>

#include "shell.h"

namespace Broker {

	struct Session_component;
	struct Root;
	struct Main;
}


/*
 * One viewer. The file is copied while the session is made, so the answer is there when
 * the viewer asks for the content. It gets the copy or nothing, and no reason.
 */
struct Broker::Session_component : Rpc_object<Rom_session>
{
	Shell &_shell;
	Viewer _viewer;

	Session_component(Shell &shell, unsigned number)
	: _shell(shell), _viewer(shell.viewers, number) {
		_shell.event(Logic::Event::ASK, { _viewer.number, 0 }); }

	~Session_component() {
		_shell.event(Logic::Event::VIEWER_GONE, { _viewer.number, 0 }); }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(_shell.content(_viewer.number)); }

	void sigh(Signal_context_capability sigh) override { _viewer.sigh = sigh; }
};


struct Broker::Root : Root_component<Session_component>
{
	Shell &_shell;

	Root(Env &env, Allocator &alloc, Shell &shell)
	: Root_component(env.ep(), alloc), _shell(shell) { }

	/* what the viewer writes in its request is not even looked at (rule R4) */
	Create_result _create_session(char const *) override
	{
		unsigned const number = _shell.new_viewer();
		if (!number)
			return Create_error::DENIED;

		return _alloc_obj(_shell, number);
	}
};


struct Broker::Main
{
	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	Timer::Connection _timer { _env };

	Folder      _folder { _env, _timer };
	Copy        _copy   { _env };
	Shell       _shell  { _folder, _copy, _timer,
	                      _config.node().attribute_value("take_back_after_ms", (uint64_t)0) };
	Sliced_heap _heap   { _env.ram(), _env.rm() };
	Root        _root   { _env, _heap, _shell };

	void _handle_heartbeat() { _env.parent().heartbeat_response(); }

	Io_signal_handler<Main> _heartbeat { _env.ep(), *this, &Main::_handle_heartbeat };

	Main(Env &env) : _env(env)
	{
		_env.parent().heartbeat_sigh(_heartbeat);
		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


/*
 * init asks this program all the time if it is alive, and starts it again if no answer
 * comes. While it waits for the file server to start it cannot answer, and to start again
 * would not help. So init is told not to ask until everything is there. Nothing can be
 * lent before that.
 */
void Component::construct(Genode::Env &env)
{
	env.parent().heartbeat_sigh(Genode::Signal_context_capability());
	Genode::log("waits for the folder");

	static Broker::Main main(env);
}
