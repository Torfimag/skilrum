/*
 * In the place of the Rust logic, for the test of the shell of the file broker. It does as
 * it should until a file is to be taken back. Then it gives an order that the real one
 * never would. WRONG says which.
 */

#include <logic.h>

using namespace Logic;

static unsigned requests = 0;

Step Logic::logic_loan_step(Loan loan, Event event, Id id)
{
	switch (event) {
	case Event::ASK:
		loan = { 1, { id.viewer, ++requests } };
		return { loan, Action::OPEN_PICKER, loan.now };
	case Event::CONFIRM:     return { loan, Action::COPY, id };
	case Event::COPIED:      return { loan, Action::LEND, id };
	case Event::VIEWER_GONE: return { loan, Action::FREE, loan.now };
	case Event::TAKE_BACK:   return WRONG;
	default:                 return { loan, Action::NOTHING, { } };
	}
}

unsigned Logic::logic_time_to_let_go_ms() { return 500; }

File Logic::logic_judge_file(unsigned, unsigned long) { return File::MAY_BE_LENT; }
