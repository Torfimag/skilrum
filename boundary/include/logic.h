/*
 * The Rust logic, as seen from the C++ shell.
 *
 * Must agree with boundary/src/lib.rs. A test there compares the numbers, and
 * ./test deep calls everything through this file.
 *
 * Uses no other header, because Genode does not have the standard ones.
 */

#ifndef _LOGIC_H_
#define _LOGIC_H_

namespace Logic {

	enum class Event : unsigned {
		ASK         = 1,  /* the viewer asks for a file                     */
		CONFIRM     = 2,  /* the user confirmed, and the copy is ready      */
		DECLINE     = 3,  /* the user said no, or something failed          */
		TAKE_BACK   = 4,  /* the user takes the file back                   */
		TIME_UP     = 5,  /* the time the viewer has to let go is over      */
		VIEWER_GONE = 6   /* the viewer has stopped or been started again   */
	};

	enum class Action : unsigned {
		NOTHING      = 0,
		OPEN_PICKER  = 1,  /* for the number in 'Step::request'              */
		CLOSE_PICKER = 2,
		LEND         = 3,  /* give the viewer the copy                       */
		REFUSE       = 4,  /* tell the viewer "not granted", without reason  */
		NOTIFY       = 5,  /* tell the viewer "taken back", start the clock  */
		FREE         = 6   /* free the copy, whatever the viewer is doing    */
	};

	/*
	 * Belongs to the logic, the shell only keeps it between the calls. Start
	 * with 'Loan loan { };', which sets it to zero.
	 */
	struct Loan { unsigned stage, request; };

	struct Step { Loan loan; Action action; unsigned request; };

	extern "C" {

		/* 'request' is ignored for events that are not about a request */
		Step logic_loan_step(Loan, Event, unsigned request);

		/*
		 * Write the name to 'out' so that it cannot mislead the user, and
		 * return the length. There is no zero at the end. The result 0 means
		 * that the name cannot be shown, and then the file must be refused.
		 */
		unsigned long logic_show_name(char const *name, unsigned long name_len,
		                              char *out, unsigned long out_len);
	}

	static_assert(sizeof(unsigned) == 4 && sizeof(unsigned long) == sizeof(void *));
	static_assert(sizeof(Loan) == 8 && sizeof(Step) == 16);
}

#endif /* _LOGIC_H_ */
