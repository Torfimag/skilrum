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
	 * and never uses one again. The logic numbers the requests.
	 *
	 * Both start from 1 again when the program does. So they must never leave
	 * it, neither to a viewer nor to the picker. Tell answers apart by the
	 * capability they come through, a new one for every request. The picker
	 * must be a client of this program, so that both are started again.
	 */
	struct Id { unsigned viewer, request; };

	/* always say which one, with the 'Id' the logic gave in 'Step::id' */
	enum class Event : unsigned {
		ASK         = 1,  /* a viewer asks for a file, request is ignored   */
		CONFIRM     = 2,  /* the picker is closed, the user chose a file    */
		DECLINE     = 3,  /* the picker is closed, without a file           */
		COPIED      = 4,  /* the copy is whole                              */
		COPY_FAILED = 5,  /* there is no copy, not even a part of one       */
		TAKE_BACK   = 6,  /* the user takes back the file of this request   */
		TIME_UP     = 7,  /* the time the viewer has to let go is over      */
		FREED       = 8,  /* the copy is freed and its sessions are closed  */
		VIEWER_GONE = 9   /* a viewer has stopped, request is ignored       */
	};

	enum class Action : unsigned {
		NOTHING      = 0,
		OPEN_PICKER  = 1,  /* say CONFIRM or DECLINE, but only when closed   */
		CLOSE_PICKER = 2,  /* then say DECLINE. A CONFIRM will also do       */
		COPY         = 3,  /* copy what was chosen, say COPIED or COPY_FAILED.
		                      Never make a copy without being told to. It
		                      must be the file the user saw: see 'Copy' in
		                      logic/src/loan.rs                              */
		LEND         = 4,  /* give the copy to this viewer and no other      */
		REFUSE       = 5,  /* tell this viewer "not granted", without reason.
		                      Request 0: it never got a number, and whatever
		                      else is going on is not changed                */
		NOTIFY       = 6,  /* tell the viewer "taken back", start the clock  */
		FREE         = 7,  /* free the copy, whole or not, whoever has it.
		                      Then say FREED. The id is zeros if 'Loan' was
		                      damaged. Then close the picker too             */
		SHOW_REMOVED = 8   /* tell the user that the file is no longer lent  */
	};

	/*
	 * Belongs to the logic. The shell keeps it between the calls and must never
	 * change it or read it. Start with 'Loan loan { };', which sets it to zero.
	 */
	struct Loan { unsigned stage; Id now; };

	/* what to do, and for which viewer and request */
	struct Step { Loan loan; Action action; Id id; };

	/*
	 * Whether a user may choose a file by the text. Only if it is WHOLE.
	 */
	enum class Kind : unsigned {
		NOTHING = 0,  /* no name to show. Leave the file out, and say so      */
		WHOLE   = 1,  /* the whole name. Must not be hidden or cut on screen  */
		CUT     = 2   /* only the beginning. Does not say which file it is    */
	};

	struct Shown { Kind kind; unsigned long length; };

	/*
	 * Whether a file may be lent. Ask before it is opened and before any memory is
	 * used for it. The reason for a no is for the user, never for the viewer.
	 */
	enum class File : unsigned {
		MAY_BE_LENT = 0,
		NOT_A_FILE  = 1,  /* a link, a folder or a device                      */
		EMPTY       = 2,  /* nothing in it, or a special file such as a pipe   */
		TOO_BIG     = 3   /* more than one megabyte (rule R6)                  */
	};

	/* a buffer this many times as long as the name always gives WHOLE */
	static constexpr unsigned long ROOM_PER_BYTE = 6;

	extern "C" {

		Step logic_loan_step(Loan, Event, Id);

		/* milliseconds from NOTIFY to TIME_UP */
		unsigned logic_time_to_let_go_ms();

		/*
		 * 'ordinary' is 1 if the file server says that it is an ordinary file, and 0
		 * for everything else. 'size' is what the file server says, in bytes.
		 */
		File logic_judge_file(unsigned ordinary, unsigned long size);

		/*
		 * Write the name to 'out' so that it cannot mislead the user. There is
		 * no zero at the end. This is the only way a name may be shown: do not
		 * hand the original to anything that draws.
		 */
		Shown logic_show_name(char const *name, unsigned long name_len,
		                      char *out, unsigned long out_len);
	}

	static_assert(sizeof(unsigned) == 4 && sizeof(unsigned long) == sizeof(void *));
	static_assert(sizeof(Loan) == 12 && sizeof(Step) == 24);
	static_assert(sizeof(Shown) == 16);
}

#endif /* _LOGIC_H_ */
