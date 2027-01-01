/*
 * The copy of a file, which is what is lent. Does not exist until the logic asks for it.
 */

#ifndef _COPY_H_
#define _COPY_H_

#include <base/attached_dataspace.h>
#include <base/env.h>

namespace Broker {

	using namespace Genode;

	struct Copy;
}


struct Broker::Copy : Noncopyable
{
	/* what comes before the file, see docs/kontrakt.md. The viewer has the same in text.h */
	struct Header { uint32_t version, length; };

	static constexpr uint32_t VERSION = 1;

	/* what must be left for everything else when the copy is made */
	static constexpr size_t SPARE_RAM = 64*1024, SPARE_CAPS = 8;

	Env &_env;

	Ram::Allocator::Result _memory { };   /* nothing */

	Copy(Env &env) : _env(env) { }

	/* what a viewer can be given. Invalid if there is no copy */
	Dataspace_capability cap() const
	{
		return _memory.convert<Dataspace_capability>(
			[&] (Ram::Allocation const &memory) { return memory.cap; },
			[&] (Ram::Error)                    { return Ram::Capability(); });
	}

	bool exists() const { return cap().valid(); }

	/*
	 * This must be asked first. When the memory is used up, Genode does not say no. It
	 * asks the parent for more and waits until it comes. Nobody would then get an answer
	 * from this program.
	 */
	bool room_for(size_t length) const
	{
		Pd_session::Stats const stats = _env.pd().stats();

		return stats.ram .avail().value >= sizeof(Header) + length + SPARE_RAM
		    && stats.caps.avail().value >= SPARE_CAPS;
	}

	/*
	 * 'fill' writes the file where it is told to, and says if all of it is there. If this
	 * returns false there is no copy, and nothing is left of an unfinished one.
	 */
	bool make(uint32_t const length, auto const &fill)
	{
		_memory = _env.ram().try_alloc(sizeof(Header) + length);

		bool whole = false;
		try {
			/* the memory can be reached from here only until the end of this block */
			Attached_dataspace here { _env.rm(), cap() };
			*here.local_addr<Header>() = { VERSION, length };
			whole = fill(here.local_addr<char>() + sizeof(Header));
		}
		catch (...) { }

		if (!whole) {
			free();
			return false;
		}

		/*
		 * From now on the memory can only be attached for reading, whoever does it, and
		 * that cannot be undone. Genode does not say if it went well. It cannot fail for
		 * memory that this program has got itself, and there is a test that writes to it.
		 */
		return _memory.convert<bool>(
			[&] (Ram::Allocation const &memory) { _env.ram().seal(memory.cap); return true; },
			[&] (Ram::Error)                    { return false; });
	}

	/*
	 * Core removes the memory from every address space it is attached to, waits until no
	 * processor core can reach it, and fills it with zeros before anyone else can get it.
	 */
	void free() { _memory = Ram::Error::DENIED; }
};

#endif /* _COPY_H_ */
