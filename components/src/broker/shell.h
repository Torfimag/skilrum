/*
 * Does what the Rust logic decides, and nothing else.
 *
 * It checks that an order fits what it has done so far. Only an order to free is always
 * obeyed. Such a check can only say no, and it never gives anyone a right. If an order does
 * not fit, something is wrong with the logic or with this program, and then it stops.
 *
 * Whatever goes wrong is one of two kinds. Either there is no copy, and then the viewer is
 * refused and the next one is treated as usual: see '_make_copy'. Or something can no
 * longer be trusted: see '_stop'. docs/manual/broker.md has the whole list.
 */

#ifndef _SHELL_H_
#define _SHELL_H_

#include <base/log.h>
#include <base/registry.h>
#include <base/sleep.h>
#include <timer_session/connection.h>

#include <logic.h>

#include "copy.h"
#include "folder.h"

namespace Broker {

	struct Viewer;
	struct Clock;
	struct Shell;
}


/* a session, with a number that the viewer neither chooses nor sees */
struct Broker::Viewer : Noncopyable
{
	using Viewers = Registry<Viewer>;

	unsigned const number;

	Signal_context_capability sigh { };   /* where it wants to be told */

	Viewers::Element _element;

	Viewer(Viewers &viewers, unsigned number)
	: number(number), _element(viewers, *this) { }
};


/*
 * Rings once, never before the time that was set last. The one in Genode can do that: when
 * it is set again, an old ring may already be waiting for its turn.
 */
struct Broker::Clock : Noncopyable
{
	Timer::Connection &_timer;
	Shell             &_shell;

	void (Shell::* const _ring)();

	uint64_t _due_ms = 0;

	void _handle(Duration)
	{
		uint64_t const now_ms = _timer.elapsed_ms();

		if (now_ms < _due_ms)
			_timeout.schedule(Microseconds { (_due_ms - now_ms)*1000 });
		else
			(_shell.*_ring)();
	}

	Timer::One_shot_timeout<Clock> _timeout { _timer, *this, &Clock::_handle };

	Clock(Timer::Connection &timer, Shell &shell, void (Shell::*ring)())
	: _timer(timer), _shell(shell), _ring(ring) { }

	/* 'ms' must be so short that it can be counted in microseconds */
	void set(uint64_t const ms)
	{
		_due_ms = _timer.elapsed_ms() + ms;
		_timeout.schedule(Microseconds { ms*1000 });
	}
};


struct Broker::Shell : Noncopyable
{
	/* each one costs this program some work, and all share the same loan */
	static constexpr unsigned MAX_VIEWERS = 4;

	Folder            &_folder;
	Copy              &_copy;
	Timer::Connection &_timer;

	Logic::Loan _loan        { };
	unsigned    _last_viewer = 0;
	Logic::Id   _copied      { };   /* who the copy was made for             */
	Logic::Id   _lent        { };   /* who can get the copy, zeros if nobody */
	Logic::Id   _shown       { };   /* what the user can take back           */
	Logic::Id   _notified    { };   /* what the clock is running for         */
	uint64_t    _notified_at = 0;   /* in milliseconds                       */

	Viewer::Viewers viewers { };

	void _handle_time_up() { event(Logic::Event::TIME_UP, _notified); }

	Clock _time_up { _timer, *this, &Shell::_handle_time_up };

	/*
	 * The user, until there is a file picker (P3.1). It says yes to every request at
	 * once. If the time is not 0 it takes the file back that long after it was lent.
	 */
	uint64_t const _take_back_after_ms;

	static constexpr uint64_t MAX_TAKE_BACK_MS = 24*60*60*1000;

	void _handle_take_back() { event(Logic::Event::TAKE_BACK, _shown); }

	Clock _take_back { _timer, *this, &Shell::_handle_take_back };

	Shell(Folder &folder, Copy &copy, Timer::Connection &timer, uint64_t take_back_after_ms)
	:
		_folder(folder), _copy(copy), _timer(timer), _take_back_after_ms(take_back_after_ms)
	{
		if (_take_back_after_ms > MAX_TAKE_BACK_MS)
			_stop("the time in the config is too long");
	}

	static bool _same(Logic::Id const a, Logic::Id const b) {
		return a.viewer == b.viewer && a.request == b.request; }

	/* the log never says what a file is called or what is in it (docs/kontrakt.md) */
	static void _log(Logic::Id const id, auto &&... what) {
		log("viewer ", id.viewer, ", request ", id.request, ": ", what...); }

	/*
	 * A number for a new viewer, never the same twice. If there is none the viewer must
	 * be turned away, and 0 is returned.
	 */
	unsigned new_viewer()
	{
		unsigned here = 0;
		viewers.for_each([&] (Viewer const &) { here++; });

		if (here >= MAX_VIEWERS || _last_viewer == ~0u) {
			log("a viewer was turned away");
			return 0;
		}
		return ++_last_viewer;
	}

	void event(Logic::Event event, Logic::Id id)
	{
		Logic::Step const step = Logic::logic_loan_step(_loan, event, id);
		_loan = step.loan;
		_carry_out(step.action, step.id);
	}

	/* what this viewer may have right now */
	Dataspace_capability content(unsigned viewer) const {
		return _lent.viewer && _lent.viewer == viewer ? _copy.cap() : Dataspace_capability(); }

	/*
	 * Take back the file and never answer again, so that init starts this program once
	 * more, and the viewer with it. It must not exit instead. That was tried: init then
	 * starts this program again, but not the viewer.
	 */
	[[noreturn]] void _stop(char const *why)
	{
		_lent = _copied = { };
		_copy.free();
		error("stopped: ", why);
		sleep_forever();
	}

	/* copy the file. Returns null, or why there is no copy. The viewer is not told why */
	char const *_make_copy()
	{
		Folder::Found const file = _folder.find();
		if (!file.exists)
			return "it is not there";

		switch (Logic::logic_judge_file(file.ordinary, file.size)) {
		case Logic::File::MAY_BE_LENT: break;
		case Logic::File::NOT_A_FILE:  return "not an ordinary file";
		case Logic::File::EMPTY:       return "empty";
		case Logic::File::TOO_BIG:     return "too big";
		default:                       return "unknown answer from the logic";
		}

		if (!_copy.room_for(file.size))
			return "no room";

		/* the logic has said that the size is at most a megabyte, so 32 bits are enough */
		bool const whole = _copy.make(uint32_t(file.size), [&] (char *to) {
			Folder::Read const result = _folder.read(to, file);
			if (result == Folder::Read::NO_ANSWER)
				_stop("the file server does not answer");
			if (result == Folder::Read::OTHER_ANSWER)
				_stop("the file server gave another answer");
			return result == Folder::Read::DONE; });

		return whole ? nullptr : "could not be read";
	}

	void _carry_out(Logic::Action const action, Logic::Id const id)
	{
		using Logic::Action;
		using Logic::Event;

		switch (action) {

		case Action::OPEN_PICKER:
			_log(id, "asked");
			event(Event::CONFIRM, id);
			break;

		case Action::CLOSE_PICKER:
			/* there is no picker yet, so it is closed already */
			event(Event::DECLINE, id);
			break;

		case Action::COPY: {
			if (_copy.exists())
				_stop("told to copy while there is a copy");

			char const * const problem = _make_copy();
			if (problem) {
				_log(id, "no copy, ", problem);
				event(Event::COPY_FAILED, id);
			} else {
				_copied = id;
				event(Event::COPIED, id);
			}
			break;
		}

		case Action::LEND:
			if (!_copy.exists() || !_same(_copied, id))
				_stop("told to lend what was not copied for this viewer");

			_lent = _shown = id;
			_log(id, "lent");

			if (_take_back_after_ms)
				_take_back.set(_take_back_after_ms);
			break;

		case Action::REFUSE:
			_log(id, "refused");
			break;

		case Action::NOTIFY:
			if (!_same(_lent, id))
				_stop("told to take back what is not lent");

			viewers.for_each([&] (Viewer const &viewer) {
				if (viewer.number == id.viewer && viewer.sigh.valid())
					Signal_transmitter(viewer.sigh).submit(); });

			/*
			 * This replaces a time that was set before. Do not discard it when the copy is
			 * freed: that may be done by the clock itself, which then waits for itself for
			 * ever. If it rings after that, it is about an old request, which the logic
			 * ignores.
			 */
			_notified    = id;
			_notified_at = _timer.elapsed_ms();
			_time_up.set(Logic::logic_time_to_let_go_ms());
			_log(id, "taken back");
			break;

		/* always obeyed, whoever it is about. It can only take something away */
		case Action::FREE:
			/* the session is still there but leads to nothing */
			_lent = _copied = { };
			_copy.free();
			if (id.request && _notified.request == id.request)
				_log(id, "freed after ", _timer.elapsed_ms() - _notified_at, " ms");
			else
				_log(id, "freed");
			event(Event::FREED, id);
			break;

		case Action::SHOW_REMOVED:
			if (_copy.exists())
				_stop("told that the file is gone while there is a copy");
			_shown = { };
			break;

		case Action::NOTHING:
			break;

		default:
			_stop("told something unknown");
		}
	}
};

#endif /* _SHELL_H_ */
