/*
 * What both fuzzers need. Each buffer ends right before a page that must not be
 * touched. Reading or writing one byte too many therefore stops the program, even in
 * code that was compiled without extra checks.
 */

#ifndef _COMMON_H_
#define _COMMON_H_

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/mman.h>

#define CHECK(condition) \
	do { if (!(condition)) { \
		fprintf(stderr, "broken: %s, line %d\n", #condition, __LINE__); \
		abort(); } } while (0)

/* called by the logic if it panics, which it must not be able to do */
extern "C" void the_logic_can_panic() { fprintf(stderr, "panic\n"); abort(); }

/* named in Rust's own library, never called because we build with panic=abort */
extern "C" void rust_eh_personality() { abort(); }


class Buffer
{
	private:

		static constexpr size_t PAGE = 4096, PAGES = 2, SIZE = PAGE*PAGES;
		static constexpr char   UNTOUCHED = '\x5a';

		char *_base;

	public:

		Buffer()
		{
			_base = (char *)mmap(nullptr, SIZE + PAGE, PROT_READ | PROT_WRITE,
			                     MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
			CHECK(_base != MAP_FAILED);
			CHECK(mprotect(_base + SIZE, PAGE, PROT_NONE) == 0);
		}

		/* 'length' bytes, right before the forbidden page */
		char *place(size_t length)
		{
			CHECK(length <= SIZE);
			memset(_base, UNTOUCHED, SIZE);
			return _base + SIZE - length;
		}

		bool untouched_before(char const *start) const
		{
			for (char const *p = _base; p < start; p++)
				if (*p != UNTOUCHED) return false;
			return true;
		}
};


inline void append_utf8(std::string &to, unsigned c)
{
	auto add = [&] (unsigned byte) { to.push_back((char)byte); };
	if      (c < 0x80)    { add(c); }
	else if (c < 0x800)   { add(0xc0 | c >> 6);  add(0x80 | (c & 63)); }
	else if (c < 0x10000) { add(0xe0 | c >> 12); add(0x80 | (c >> 6 & 63));
	                        add(0x80 | (c & 63)); }
	else                  { add(0xf0 | c >> 18); add(0x80 | (c >> 12 & 63));
	                        add(0x80 | (c >> 6 & 63)); add(0x80 | (c & 63)); }
}

#endif /* _COMMON_H_ */
