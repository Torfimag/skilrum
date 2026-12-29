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
		size_t const length = Logic::logic_show_name(name, N - 1, out, sizeof(out));

		log("name '", Cstring(out, length), "'");
	}

	void events()
	{
		using Logic::Event;

		struct { Event event; unsigned request; } const events[] {
			{ Event::ASK,         0 },
			{ Event::CONFIRM,     7 },   /* not the number that was given */
			{ Event::CONFIRM,     1 },
			{ Event::TAKE_BACK,   0 },
			{ Event::TIME_UP,     1 },
			{ Event::ASK,         0 },
			{ Event::DECLINE,     2 },
			{ Event::ASK,         0 },
			{ Event::VIEWER_GONE, 0 },
		};

		Logic::Loan loan { };
		for (auto const &e : events) {
			Logic::Step const step = Logic::logic_loan_step(loan, e.event, e.request);
			loan = step.loan;
			log("event ", unsigned(e.event), " action ", unsigned(step.action),
			    " request ", step.request);
		}

		Logic::Loan const damaged { .stage = 77, .request = 1 };
		log("damaged, action ",
		    unsigned(Logic::logic_loan_step(damaged, Event::ASK, 0).action));
	}
}


void Component::construct(Genode::Env &)
{
	show<1024>("\u00c5rsbudget 2027.txt");
	show<1024>("faktura\u202efdp.exe");
	show<1024>("rad\r\n[init -> judge] rad");
	show<1024>("\xff\xc3");
	show<1024>("a\0b");
	show<  12>("ett alldeles f\u00f6r l\u00e5ngt namn.txt");
	show<   2>("abc");
	events();
	log("done");
}
