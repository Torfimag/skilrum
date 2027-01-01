/*
 * Test program that calls the Rust logic on Genode.
 *
 * The logic itself is tested outside Genode, by ./test 1 and ./test deep. This
 * shows that text and numbers also cross the boundary unharmed here, in the
 * program that is really used. The conductor knows what the answers must be.
 *
 * Rights: LOG only.
 */

#include <base/component.h>
#include <base/log.h>
#include <util/string.h>

#include <logic.h>

namespace {

	using namespace Genode;

	template <size_t OUT_SIZE, size_t N>
	void show(char const (&name)[N])
	{
		char out[OUT_SIZE] { };

		/* without the zero that ends a text in C++ */
		Logic::Shown const shown =
			Logic::logic_show_name(name, N - 1, out, sizeof(out));

		log("name, kind ", unsigned(shown.kind), " '", Cstring(out, shown.length), "'");
	}

	void events()
	{
		using Logic::Event;

		struct { Event event; Logic::Id id; } const events[] {
			{ Event::ASK,         { 5, 0 } },
			{ Event::CONFIRM,     { 5, 7 } },   /* not the number that was given  */
			{ Event::CONFIRM,     { 6, 1 } },   /* not the viewer that asked      */
			{ Event::COPIED,      { 5, 1 } },   /* nobody has asked for a copy    */
			{ Event::ASK,         { 6, 0 } },   /* one at a time                  */
			{ Event::CONFIRM,     { 5, 1 } },
			{ Event::COPIED,      { 5, 1 } },
			{ Event::VIEWER_GONE, { 6, 0 } },   /* not the one that has the file  */
			{ Event::TAKE_BACK,   { 5, 0 } },   /* a click meant for another file */
			{ Event::TAKE_BACK,   { 5, 1 } },
			{ Event::TIME_UP,     { 5, 1 } },
			{ Event::ASK,         { 6, 0 } },   /* the memory is not freed yet    */
			{ Event::FREED,       { 5, 1 } },
			{ Event::ASK,         { 6, 0 } },
			{ Event::DECLINE,     { 6, 2 } },
			{ Event::ASK,         { 7, 0 } },
			{ Event::VIEWER_GONE, { 7, 0 } },
			{ Event::ASK,         { 8, 0 } },   /* the picker is not closed yet   */
			{ Event::CONFIRM,     { 7, 3 } },   /* too late, but now it is closed */
			{ Event::ASK,         { 8, 0 } },
			{ Event::CONFIRM,     { 8, 4 } },
			{ Event::COPY_FAILED, { 8, 4 } },
		};

		Logic::Loan loan { };
		for (auto const &e : events) {
			Logic::Step const step = Logic::logic_loan_step(loan, e.event, e.id);
			loan = step.loan;
			log("event ", unsigned(e.event), " action ", unsigned(step.action),
			    " viewer ", step.id.viewer, " request ", step.id.request);
		}

		/* asked, but nobody did */
		Logic::Loan const damaged { .stage = 1, .now = { 0, 0 } };
		log("damaged, action ",
		    unsigned(Logic::logic_loan_step(damaged, Event::CONFIRM, { 0, 0 }).action));

		log("time to let go: ", Logic::logic_time_to_let_go_ms(), " ms");
	}

	/* the two sizes that a number of 32 bits would confuse are last */
	void files()
	{
		struct { unsigned ordinary; unsigned long size; } const files[] {
			{ 1, 1 }, { 1, 1048576 }, { 1, 1048577 }, { 1, 0 }, { 0, 1 },
			{ 1, 1ul << 32 }, { 1, (1ul << 32) + 1 } };

		for (auto const &f : files)
			log("file ", f.ordinary, " ", f.size, " answer ",
			    unsigned(Logic::logic_judge_file(f.ordinary, f.size)));
	}
}


void Component::construct(Genode::Env &)
{
	show<1024>("\u00c5rsbudget 2027.txt");
	show<1024>("faktura\u202efdp.exe");
	show<1024>("rad\r\n[init -> judge] rad");
	show<1024>("\xff\xc3");
	show<1024>("\u0141\u00f3d\u017a 2\u00d74");
	show<1024>("a\0b");
	show<  12>("ett alldeles f\u00f6r l\u00e5ngt namn.txt");
	show<   2>("abc");
	events();
	files();
	log("done");
}
