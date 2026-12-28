/*
 * Test program that lends one page of memory and takes it back.
 *
 * It plays the part the file broker will have in the proof of concept, but it
 * is only a test program: it lends to a single client, once.
 *
 * It offers a ROM session. The page holds a text that is unique to the test
 * run, taken from the ROM module "token". After a while the client is told to
 * let go. A fixed time later the memory is freed, whatever the client does.
 *
 * Config: revoke="yes" frees the memory. revoke="no" keeps it. The latter is
 *         the twin that shows that the test can see a successful read.
 *
 * Rights: LOG, Timer, ROM "token".
 */

#include <base/attached_ram_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <root/component.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>
#include <util/string.h>

namespace Lender {

	using namespace Genode;

	struct Loan;
	struct Session_component;
	struct Root;
	struct Main;
}


/* the memory that is lent, and whom to tell when it is taken back */
struct Lender::Loan : Noncopyable
{
	static constexpr size_t SIZE = 4096;

	Constructible<Attached_ram_dataspace> _ram { };

	Signal_context_capability sigh { };

	Loan(Env &env, Attached_rom_dataspace const &token)
	{
		_ram.construct(env.ram(), env.rm(), SIZE);
		copy_cstring(_ram->local_addr<char>(), token.local_addr<char const>(),
		             min(size_t(SIZE), token.size()));
	}

	Dataspace_capability cap() const
	{
		return _ram.constructed() ? Dataspace_capability(_ram->cap())
		                          : Dataspace_capability();
	}

	/* ask the client to let go */
	void notify() { if (sigh.valid()) Signal_transmitter(sigh).submit(); }

	/* core removes the memory from every address space it is attached to */
	void free() { _ram.destruct(); }
};


struct Lender::Session_component : Rpc_object<Rom_session>
{
	Loan &_loan;

	Session_component(Loan &loan) : _loan(loan) { }

	Rom_dataspace_capability dataspace() override {
		return static_cap_cast<Rom_dataspace>(_loan.cap()); }

	void sigh(Signal_context_capability sigh) override { _loan.sigh = sigh; }
};


struct Lender::Root : Root_component<Session_component, Single_client>
{
	Loan &_loan;

	Root(Env &env, Allocator &alloc, Loan &loan)
	: Root_component(env.ep(), alloc), _loan(loan) { }

	Create_result _create_session(char const *) override { return _alloc_obj(_loan); }
};


struct Lender::Main
{
	/* times in microseconds, counted from the start of the lender */
	static constexpr uint64_t NOTICE = 3'000'000,  /* the client is told      */
	                          FREE   = 3'500'000,  /* the memory is freed     */
	                          OVER   = 6'500'000;  /* the test has seen enough */

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };
	Attached_rom_dataspace _token  { _env, "token"  };

	bool const _revoke = _config.node().attribute_value("revoke", true);

	Loan        _loan { _env, _token };
	Sliced_heap _heap { _env.ram(), _env.rm() };
	Root        _root { _env, _heap, _loan };

	Timer::Connection _timer { _env };

	void _handle_notice(Duration)
	{
		log("notice sent");
		_loan.notify();
	}

	void _handle_free(Duration)
	{
		if (_revoke) {
			_loan.free();
			log("memory freed");
		} else {
			log("memory kept");
		}
	}

	void _handle_over(Duration) { log("test over"); }

	Timer::One_shot_timeout<Main>
		_notice { _timer, *this, &Main::_handle_notice },
		_free   { _timer, *this, &Main::_handle_free   },
		_over   { _timer, *this, &Main::_handle_over   };

	Main(Env &env) : _env(env)
	{
		_notice.schedule(Microseconds { NOTICE });
		_free  .schedule(Microseconds { FREE   });
		_over  .schedule(Microseconds { OVER   });

		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Lender::Main main(env); }
