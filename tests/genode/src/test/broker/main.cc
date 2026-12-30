/*
 * Test program that plays the file broker for the document viewer.
 *
 * It lends one file, the ROM module "content", as a copy that is made like
 * docs/kontrakt.md says: a version and a length, then the file, sealed before it is
 * lent. It decides nothing. The program "lender" is the one that tries the logic.
 *
 * Config: length="..."        how much of "content" the file is
 *         gives="file"        the file
 *         gives="nothing"     a session, but no file
 *         gives="nobody"      not even a session
 *         gives="lie"         a copy that says that the file is 4096 bytes longer than
 *                             it is. Memory comes in pages of that size, so the end
 *                             is outside
 *         takes_back_ms="..." when to take the file back, counted from when it was
 *                             lent. 500 ms later the memory is gone. 0 is never.
 *
 * Rights: LOG, Timer, ROM "content".
 */

#include <base/attached_ram_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <root/component.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>

namespace Broker {

	using namespace Genode;

	using Gives = String<16>;

	struct Copy;
	struct Session_component;
	struct Root;
	struct Main;
}


struct Broker::Copy : Noncopyable
{
	static constexpr size_t   HEADER    = 8;
	static constexpr unsigned VERSION   = 1;
	static constexpr uint64_t TIME_LEFT = 500;   /* ms, as in the logic */

	Env &_env;

	Attached_rom_dataspace _config  { _env, "config" };
	Attached_rom_dataspace _content { _env, "content" };

	Gives    const gives = _config.node().attribute_value("gives", Gives("file"));
	uint64_t const _when = _config.node().attribute_value("takes_back_ms", (uint64_t)0);
	size_t   const _length = _config.node().attribute_value("length", (size_t)0);

	Constructible<Attached_ram_dataspace> _ram { };

	Signal_context_capability _notice { };

	Timer::Connection _timer { _env };

	void _handle_time_up(Duration)
	{
		_ram.destruct();
		log("memory freed");
	}

	void _handle_take_back(Duration)
	{
		if (_notice.valid())
			Signal_transmitter(_notice).submit();
		log("notice sent");
		_time_up.schedule(Microseconds { TIME_LEFT*1000 });
	}

	Timer::One_shot_timeout<Copy> _take_back { _timer, *this, &Copy::_handle_take_back };
	Timer::One_shot_timeout<Copy> _time_up   { _timer, *this, &Copy::_handle_time_up };

	Copy(Env &env) : _env(env)
	{
		if (gives != "file" && gives != "lie")
			return;

		if (_length > _content.size()) {
			error("the content is shorter than the config says");
			return;
		}
		_ram.construct(_env.ram(), _env.rm(), HEADER + _length);

		uint32_t const length = uint32_t(_length + (gives == "lie" ? 4096 : 0));
		uint32_t const header[] { VERSION, length };
		memcpy(_ram->local_addr<char>(), header, HEADER);
		memcpy(_ram->local_addr<char>() + HEADER, _content.local_addr<char const>(), _length);
		_env.ram().seal(_ram->cap());
	}

	void notice(Signal_context_capability const notice) { _notice = notice; }

	Dataspace_capability lend()
	{
		if (!_ram.constructed()) {
			log("lent nothing");
			return { };
		}
		log("lent a file");
		if (_when)
			_take_back.schedule(Microseconds { _when*1000 });
		return _ram->cap();
	}
};


struct Broker::Session_component : Rpc_object<Rom_session>
{
	Copy &_copy;

	Session_component(Copy &copy) : _copy(copy) { }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(_copy.lend()); }

	void sigh(Signal_context_capability sigh) override { _copy.notice(sigh); }
};


struct Broker::Root : Root_component<Session_component>
{
	Copy &_copy;

	Root(Env &env, Allocator &alloc, Copy &copy)
	: Root_component(env.ep(), alloc), _copy(copy) { }

	/* what the viewer asks for is written down, to see that it says nothing (R4) */
	Create_result _create_session(char const *args) override
	{
		log("asked with ", args);

		if (_copy.gives == "nobody")
			return Create_error::DENIED;

		return _alloc_obj(_copy);
	}
};


struct Broker::Main
{
	Env &_env;

	Copy        _copy { _env };
	Sliced_heap _heap { _env.ram(), _env.rm() };
	Root        _root { _env, _heap, _copy };

	Main(Env &env) : _env(env)
	{
		log("ready");
		_env.parent().announce(_env.ep().manage(_root));
	}
};


void Component::construct(Genode::Env &env) { static Broker::Main main(env); }
