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
			/* the only other signs allowed are the letters from U+00C0 to U+00FF */
			CHECK(c == 0xc3 && i + 1 < text.size());
			unsigned char const next = text[i + 1];
			CHECK(next >= 0x80 && next <= 0xbf && next != 0x97 && next != 0xb7);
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

static bool operator == (Logic::Id const &a, Logic::Id const &b) {
	return a.viewer == b.viewer && a.request == b.request; }


static void check_loan(uint8_t const *data, size_t size)
{
	using namespace Logic;

	enum { FREE, ASKED, LENT, CLOSING, FREEING } now = FREE;

	Loan     loan { };
	Id       current { };      /* the last request that was given a number */
	bool     ended = false;

	/* sometimes start close to the last number there is */
	if (size && data[0] & 1) loan.now.request = current.request = ~0u - 2;

	for (size_t i = 1; i + 1 < size; i += 2) {

		/* the shell's memory is damaged so that it cannot be right */
		bool const damaged = data[i] >= 0xfc;
		switch (data[i]) {
		case 0xfc: loan = { .stage = 5u + data[i + 1], .now = current };         break;
		case 0xfd: loan = { .stage = 1u + data[i + 1] % 4, .now = { 0, 7 } };    break;
		case 0xfe: loan = { .stage = 1u + data[i + 1] % 4, .now = { 7, 0 } };    break;
		case 0xff: loan = { .stage = 0, .now = { 1u + data[i + 1], 7 } };        break;
		default: break;
		}

		Event const event = Event(data[i] % 9);   /* 0 and 8 do not exist */

		unsigned const viewers[]  { current.viewer, 1, 2, 0, ~0u };
		unsigned const requests[] { current.request, current.request - 1,
		                            current.request + 1, 0, ~0u, data[i + 1] };
		Id   const id    { viewers[data[i + 1] / 6 % 5], requests[data[i + 1] % 6] };
		bool const right = id == current;
		bool const its   = id.viewer == current.viewer;

		Step const step = logic_loan_step(loan, event, id);
		loan = step.loan;

		if (damaged) {
			CHECK(step.action == Action::FREE && step.id == Id { });
			now     = FREE;
			current = { 0, ~0u };
			ended   = true;
			continue;
		}

		Action expected = Action::NOTHING;
		Id     about    = current;

		if (event == Event::ASK) {
			if (now == FREE && id.viewer && current.request != ~0u) {
				CHECK(!ended);
				current  = about = { id.viewer, current.request + 1 };
				expected = Action::OPEN_PICKER;
				now      = ASKED;
			} else {
				expected = Action::REFUSE;
				about    = { id.viewer, 0 };
			}
		}
		else if (event == Event::CONFIRM && now == ASKED && right) {
			expected = Action::LEND;         now = LENT; }
		else if (event == Event::DECLINE && now == ASKED && right) {
			expected = Action::REFUSE;       now = FREE; }
		else if (event == Event::VIEWER_GONE && now == ASKED && its) {
			expected = Action::CLOSE_PICKER; now = FREE; }
		else if (event == Event::TAKE_BACK && now == LENT && right) {
			expected = Action::NOTIFY;       now = CLOSING; }
		else if ((event == Event::VIEWER_GONE && its && (now == LENT || now == CLOSING))
		      || (event == Event::TIME_UP   && right && now == CLOSING)
		      || (event == Event::TAKE_BACK && right && now == CLOSING)) {
			expected = Action::FREE;         now = FREEING; }
		else if (event == Event::FREED && now == FREEING && right) {
			expected = Action::SHOW_REMOVED; now = FREE; }

		CHECK(step.action == expected);
		CHECK(step.id == (expected == Action::NOTHING ? Id { } : about));
	}
	CHECK(logic_time_to_let_go_ms() <= 1000);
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
