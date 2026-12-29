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

	/*
	 * Which viewer and which request something is about.
	 *
	 * The shell gives each session with a viewer a new number, from 1 and up,
	 * and never uses one again. A viewer must not be able to choose it. The
	 * logic numbers the requests.
	 */
	struct Id { unsigned viewer, request; };

	/* always say which one, with the 'Id' the logic gave in 'Step::id' */
	enum class Event : unsigned {
		ASK         = 1,  /* a viewer asks for a file, request is ignored   */
		CONFIRM     = 2,  /* the user confirmed, and the copy is ready      */
		DECLINE     = 3,  /* the user said no, or something failed          */
		TAKE_BACK   = 4,  /* the user takes back the file of this request   */
		TIME_UP     = 5,  /* the time the viewer has to let go is over      */
		FREED       = 6,  /* the copy is freed and its sessions are closed  */
		VIEWER_GONE = 7   /* a viewer has stopped, request is ignored       */
	};

	enum class Action : unsigned {
		NOTHING      = 0,
		OPEN_PICKER  = 1,
		CLOSE_PICKER = 2,
		LEND         = 3,  /* give the copy to this viewer and no other      */
		REFUSE       = 4,  /* tell this viewer "not granted", without reason.
		                      Request 0: it never got a number, and whatever
		                      else is going on is not changed                */
		NOTIFY       = 5,  /* tell the viewer "taken back", start the clock  */
		FREE         = 6,  /* free the copy whoever has it, then say FREED.
		                      The id is zeros if 'Loan' was damaged          */
		SHOW_REMOVED = 7   /* tell the user that the file is no longer lent  */
	};

	/*
	 * Belongs to the logic. The shell keeps it between the calls and must never
	 * change it or read it. Start with 'Loan loan { };', which sets it to zero.
	 */
	struct Loan { unsigned stage; Id now; };

	/* what to do, and for which viewer and request */
	struct Step { Loan loan; Action action; Id id; };

	extern "C" {

		Step logic_loan_step(Loan, Event, Id);

		/* milliseconds from NOTIFY to TIME_UP */
		unsigned logic_time_to_let_go_ms();

		/*
		 * Write the name to 'out' so that it cannot mislead the user, and
		 * return the length. There is no zero at the end. The result 0 means
		 * that the name cannot be shown, and then the file must be refused.
		 */
		unsigned long logic_show_name(char const *name, unsigned long name_len,
		                              char *out, unsigned long out_len);
	}

	static_assert(sizeof(unsigned) == 4 && sizeof(unsigned long) == sizeof(void *));
	static_assert(sizeof(Loan) == 12 && sizeof(Step) == 24);
}

#endif /* _LOGIC_H_ */
