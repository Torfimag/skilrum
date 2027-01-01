/*
 * Test program in the place of the file server that the file broker reads from. The
 * first time a file is opened it does something wrong. After that it is as it should be.
 *
 * It has one ordinary file, whatever name is asked for. "text" is what is in it, 40 times
 * in a row, so that it takes more than one page.
 *
 * Config: lie="short"    there is less in the file than it says that there is
 *         lie="long"     there is more
 *         lie="fails"    the reading fails
 *         lie="too much" says that much more came than was asked for
 *         lie="silent"   never answers when something is to be read
 *         lie="stingy"   wants more memory from the broker before it opens the file
 *         lie="gone"     the file is not there when it is opened
 *         lie="twice"    gives every answer two times
 *         lie="changes"  the file is changed while it is read
 *         lie="slow"     does not lie, but takes a while to read, every time
 *         lie="late"     does not lie, but is not there until after a while
 *
 * It writes how many files and folders are open every time one is closed. The broker must
 * close what it opens, also when something goes wrong.
 *
 * Rights: LOG, Timer. Offers File_system.
 */

#include <base/attached_ram_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <file_system_session/rpc_object.h>
#include <root/component.h>
#include <timer_session/connection.h>
#include <util/arg_string.h>

namespace Liar {

	using namespace Genode;

	using Lie  = String<16>;
	using Text = String<64>;

	struct File;
	struct Session_component;
	struct Root;
	struct Main;
}


struct Liar::File : Noncopyable
{
	static constexpr unsigned TIMES = 40;

	Text   const text;
	Lie    const lie;
	bool         lies = lie != "late" && lie != "slow";   /* until it has been opened once */
	size_t const size = (text.length() - 1)*TIMES;

	File(Node const &config)
	:
		text(config.attribute_value("text", Text())), lie(config.attribute_value("lie", Lie()))
	{ }

	char at(size_t i) const { return text.string()[i % (text.length() - 1)]; }
};


struct Liar::Session_component : File_system::Session_rpc_object
{
	using Packet = File_system::Packet_descriptor;

	File &_file;

	bool     _lies = false;   /* about the file that is open now */
	unsigned _open = 0;
	uint64_t _changed_ms = 1000;

	Timer::Connection _timer;

	void _handle_packets()
	{
		while (tx_sink()->packet_avail()) {

			Packet p = tx_sink()->get_packet();

			if (_lies && _file.lie == "silent")
				continue;

			if (_file.lie == "slow")
				_timer.msleep(200);

			if (_lies && _file.lie == "changes")
				_changed_ms++;

			size_t end = _file.size;
			if (_lies && _file.lie == "short") end -= 1;
			if (_lies && _file.lie == "long")  end += 1;

			size_t const at = min(size_t(p.position()), end);
			size_t length   = min(p.length(), end - at);

			char * const to = tx_sink()->packet_content(p);
			for (size_t i = 0; i < length; i++)
				to[i] = _file.at(at + i);

			if (_lies && _file.lie == "too much") length = p.length() + 100'000;

			p.length(length);
			p.succeeded(!(_lies && _file.lie == "fails"));
			tx_sink()->acknowledge_packet(p);
			if (_lies && _file.lie == "twice")
				tx_sink()->acknowledge_packet(p);
		}
	}

	Signal_handler<Session_component> _packets;

	Session_component(Env &env, Dataspace_capability memory, File &file)
	:
		Session_rpc_object(memory, env.rm(), env.ep().rpc_ep()), _file(file), _timer(env),
		_packets(env.ep(), *this, &Session_component::_handle_packets)
	{
		_tx.sigh_packet_avail(_packets);
	}

	unsigned long _opened() { return ++_open; }

	File_system::Dir_handle dir(File_system::Path const &, bool) override {
		return File_system::Dir_handle(_opened()); }

	File_system::Node_handle node(File_system::Path const &) override {
		return { _opened() }; }

	File_system::File_handle file(File_system::Dir_handle, File_system::Name const &,
	                              File_system::Mode, bool) override
	{
		_lies = _file.lies;
		_file.lies = false;
		log("opens the file, ", _lies ? "and lies" : "honestly");

		if (_lies && _file.lie == "stingy") throw Out_of_ram();
		if (_lies && _file.lie == "gone")   throw File_system::Lookup_failed();

		return File_system::File_handle(_opened());
	}

	void close(File_system::Node_handle) override { log("still open: ", --_open); }

	File_system::Status status(File_system::Node_handle) override {
		return { .size = _file.size, .type = File_system::Node_type::CONTINUOUS_FILE,
		         .rwx = { true, false, false }, .modification_time = { _changed_ms } }; }

	/* the broker never uses these */
	File_system::Symlink_handle symlink(File_system::Dir_handle, File_system::Name const &,
	                                    bool) override { throw File_system::Permission_denied(); }
	File_system::Watch_handle watch(File_system::Path const &) override { throw Out_of_ram(); }
	void control(File_system::Node_handle, File_system::Control) override { }
	void unlink(File_system::Dir_handle, File_system::Name const &) override { }
	void truncate(File_system::File_handle, File_system::file_size_t) override { }
	void move(File_system::Dir_handle, File_system::Name const &,
	          File_system::Dir_handle, File_system::Name const &) override { }
	unsigned num_entries(File_system::Dir_handle) override { return 1; }
};


struct Liar::Root : Root_component<Session_component>
{
	Env  &_env;
	File &_file;

	/* there is only one client, and the memory is used again when it comes back */
	Constructible<Attached_ram_dataspace> _memory { };

	Root(Env &env, Allocator &alloc, File &file)
	: Root_component(env.ep(), alloc), _env(env), _file(file) { }

	Create_result _create_session(char const *args) override
	{
		log("asked with ", args);
		_memory.construct(_env.ram(), _env.rm(),
		                  Arg_string::find_arg(args, "tx_buf_size").aligned_size());
		return _alloc_obj(_env, _memory->cap(), _file);
	}
};


struct Liar::Main
{
	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	File        _file { _config.node() };
	Sliced_heap _heap { _env.ram(), _env.rm() };
	Root        _root { _env, _heap, _file };

	Timer::Connection _timer { _env };

	Main(Env &env) : _env(env)
	{
		if (_file.lie == "late")
			_timer.msleep(1500);

		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Liar::Main main(env); }
