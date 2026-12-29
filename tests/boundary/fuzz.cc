/*
 * Feeds the Rust logic with random input through the C++ header, outside Genode.
 *
 * libFuzzer invents the input and keeps what reaches new code. The checks are
 * written from the rules and from logic.h, not from the Rust code, so a mistake
 * there is not repeated here.
 *
 * Each buffer ends right before a page that must not be touched. Reading or
 * writing one byte too many therefore stops the program, even in code that was
 * compiled without extra checks.
 */

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/mman.h>

#include "../../boundary/include/logic.h"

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


/*
 * Names
 */

static std::string show(std::string const &name, size_t out_length)
{
	static Buffer in_buffer, out_buffer;

	char *in  = in_buffer .place(name.size());
	char *out = out_buffer.place(out_length);
	memcpy(in, name.data(), name.size());

	size_t const length = Logic::logic_show_name(in, name.size(), out, out_length);

	CHECK(length <= out_length);
	CHECK(memcmp(in, name.data(), name.size()) == 0);
	CHECK(in_buffer.untouched_before(in) && out_buffer.untouched_before(out));
	return std::string(out, length);
}


static void append_utf8(std::string &to, unsigned c)
{
	auto add = [&] (unsigned byte) { to.push_back((char)byte); };
	if      (c < 0x80)    { add(c); }
	else if (c < 0x800)   { add(0xc0 | c >> 6);  add(0x80 | (c & 63)); }
	else if (c < 0x10000) { add(0xe0 | c >> 12); add(0x80 | (c >> 6 & 63));
	                        add(0x80 | (c & 63)); }
	else                  { add(0xf0 | c >> 18); add(0x80 | (c >> 12 & 63));
	                        add(0x80 | (c >> 6 & 63)); add(0x80 | (c & 63)); }
}


/* turn what is shown back into the name, and check every sign on the way */
static std::string read_back(std::string const &text)
{
	std::string name;
	bool space = true;

	for (size_t i = 0; i < text.size(); ) {

		unsigned char const c = text[i];

		if (c == '\\') {
			CHECK(i + 4 < text.size() && text[i + 2] == '{');
			char const kind = text[i + 1];
			size_t const end = text.find('}', i);
			CHECK(end != std::string::npos);
			std::string const digits = text.substr(i + 3, end - i - 3);
			CHECK(!digits.empty() && digits.size() <= 6);
			CHECK(digits.find_first_not_of("0123456789ABCDEF") == std::string::npos);
			CHECK(digits == "0" || digits[0] != '0');
			unsigned const number = (unsigned)strtoul(digits.c_str(), nullptr, 16);
			CHECK(kind == 'u' || kind == 'x');
			if (kind == 'u') append_utf8(name, number);
			else { CHECK(number >= 0x80 && number <= 0xff); name.push_back((char)number); }
			i = end + 1;
			space = false;

		} else if (c >= ' ' && c <= '~') {
			CHECK(!(c == ' ' && space));   /* a space that cannot be seen */
			space = c == ' ';
			name.push_back((char)c);
			i++;

		} else {
			/* the only other signs allowed are U+00C0 to U+017F */
			CHECK(c >= 0xc3 && c <= 0xc5 && i + 1 < text.size());
			CHECK(((unsigned char)text[i + 1] & 0xc0) == 0x80);
			name += text.substr(i, 2);
			i += 2;
			space = false;
		}
	}
	return name;
}


static void check_name(std::string const &name, size_t out_length)
{
	static std::string const cut_mark = "\u2026";

	/* with plenty of room, two different names never look the same */
	std::string const full = show(name, name.size()*10);
	CHECK(read_back(full) == name);
	CHECK(full.empty() || full.back() != ' ');

	std::string const shown = show(name, out_length);
	if (full.size() <= out_length) {
		CHECK(shown == full);
		return;
	}
	/* too little room: a true start of the name and a mark, or nothing at all */
	if (out_length < cut_mark.size()) {
		CHECK(shown.empty());
		return;
	}
	CHECK(shown.size() >= cut_mark.size());
	std::string const start = shown.substr(0, shown.size() - cut_mark.size());
	CHECK(shown == start + cut_mark);
	CHECK(full.compare(0, start.size(), start) == 0);
	CHECK(name.compare(0, read_back(start).size(), read_back(start)) == 0);
}


/*
 * Loans
 */

static void check_loan(uint8_t const *data, size_t size)
{
	using namespace Logic;

	Loan     loan { };
	unsigned asked = 0;        /* the last number that was given out */
	bool     open = false, lent = false, closing = false, ended = false;

	/* sometimes start close to the last number there is */
	if (size && data[0] & 1) loan.request = asked = ~0u - 2;

	for (size_t i = 1; i + 1 < size; i += 2) {

		if (data[i] == 0xff) loan.stage = 4u + data[i + 1];
		bool const damaged = loan.stage > 3;

		Event const event = Event(data[i] % 8);   /* 0 and 7 do not exist */

		unsigned const numbers[] { asked, asked - 1, asked + 1, 0, ~0u, data[i + 1] };
		unsigned const number = numbers[data[i + 1] % 6];
		bool     const right  = number == asked;

		Step const step = logic_loan_step(loan, event, number);
		loan = step.loan;
		CHECK(loan.stage <= 3 && unsigned(step.action) <= 6);

		if (damaged) {
			CHECK(step.action == Action::FREE);
			open = lent = closing = false;
			ended = true;
			asked = loan.request;
			continue;
		}

		bool const lends = open && event == Event::CONFIRM && right;
		bool const frees = lent && (event == Event::VIEWER_GONE
		                        || (closing && event == Event::TIME_UP && right));

		CHECK((step.action == Action::LEND)   == lends);
		CHECK((step.action == Action::FREE)   == frees);
		CHECK((step.action == Action::NOTIFY) == (lent && !closing && event == Event::TAKE_BACK));
		CHECK(step.action == Action::OPEN_PICKER || step.request == 0);
		CHECK(!(ended && (lends || step.action == Action::OPEN_PICKER)));

		switch (step.action) {
		case Action::OPEN_PICKER:
			CHECK(event == Event::ASK && !open && !lent && step.request > asked);
			asked = step.request;
			open  = true;
			break;
		case Action::REFUSE:
			CHECK((open && event == Event::DECLINE && right)
			   || (event == Event::ASK && !open && !lent && asked == ~0u));
			open = false;
			break;
		case Action::CLOSE_PICKER: CHECK(open && event == Event::VIEWER_GONE); open = false; break;
		case Action::LEND:         open = false; lent = true; break;
		case Action::NOTIFY:       closing = true; break;
		case Action::FREE:         lent = closing = false; break;
		case Action::NOTHING:      break;
		}
		if (event == Event::VIEWER_GONE) CHECK(!open && !lent);
	}
}


extern "C" int LLVMFuzzerTestOneInput(uint8_t const *data, size_t size)
{
	if (size < 3) return 0;

	if (data[0] & 1) {
		check_loan(data + 1, size - 1);
	} else {
		size_t const length = size - 3 < 400 ? size - 3 : 400;
		check_name(std::string((char const *)data + 3, length),
		           (size_t(data[1]) << 8 | data[2]) % 512);
	}
	return 0;
}
