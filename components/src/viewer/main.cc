/*
 * The document viewer. Shows the file it is lent, as text, in a window of its own.
 *
 * It is not trusted. Whoever wrote the file may have taken it over, so nothing that
 * matters may depend on what this program does. What it can reach is decided by the
 * kernel and by the configuration around it, see docs/rattighetskarta.md.
 *
 * May:     read the file that the user chose, draw in its window, see the pointer
 *          when it is over the window, read a font, and use a clock.
 * May not: say which file it wants, change it, or keep it when it is taken back.
 *          Get key presses. Reach any other file, or anything outside the computer.
 * Uses:    'menu_view', a helper program from Genode that does the drawing. It runs
 *          inside this program and can reach nothing that this program cannot.
 * Manual:  docs/manual/viewer.md
 */

#include <base/attached_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <dataspace/client.h>
#include <dialog/runtime.h>
#include <dialog/sub_scopes.h>
#include <rom_session/client.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>

#include <text.h>

#include "words.h"

namespace Viewer {

	using namespace Dialog;

	struct Loan;
	struct Page;
	struct Main;
}


/*
 * The file, for as long as it is lent.
 *
 * To open the session is to ask for a file. It says nothing about which one, because
 * the viewer has no say in that (rule R4). There are two ways to be told no, no
 * session and a session without a file. The viewer is not told why, and it does not
 * matter which it was: it lives on without a file.
 */
struct Viewer::Loan : Noncopyable
{
	/* the longest file with what comes before it, in whole pages of 4096 bytes */
	static constexpr size_t MAX_SIZE = (Text::HEADER + Text::MAX_FILE + 4095) & ~4095ul;

	Env &_env;

	Parent::Client                          _client { };
	Id_space<Parent::Client>::Element const _id     { _client, _env.id_space() };

	Constructible<Rom_session_client> _session { };
	Constructible<Attached_dataspace> _copy    { };

	Text::File file { };                 /* its length is 0 if there is none */
	Word       why  { Word::NO_FILE };   /* what to show instead             */

	void _ask()
	{
		String<80> const args("label=\"file\", ram_quota=", (size_t)Rom_session::RAM_QUOTA,
		                      ", cap_quota=", (unsigned)Rom_session::CAP_QUOTA);

		/* a 'Connection' would stop this program for good if the answer is no */
		_env.try_session("ROM", _id.id(), Parent::Session_args(args.string()), Affinity())
			.with_result(
				[&] (Session_capability cap) {
					_session.construct(static_cap_cast<Rom_session>(cap)); },
				[&] (Session_error) { });
	}

	/* the size is checked before the memory is used, and the length inside it too */
	void _open(Dataspace_capability const memory)
	{
		if (!memory.valid())
			return;

		why = Word::UNREADABLE;

		if (Dataspace_client(memory).size() > MAX_SIZE)
			return;

		try { _copy.construct(_env.rm(), memory); }
		catch (...) { return; }

		file = Text::text_open(_copy->local_addr<char const>(), _copy->size());

		if (file.start && !file.length)
			why = Word::EMPTY;
	}

	Loan(Env &env, Signal_context_capability notice) : _env(env)
	{
		_ask();

		if (!_session.constructed())
			return;

		/* first, so that no notice can be missed */
		_session->sigh(notice);
		_open(_session->dataspace());
	}

	/*
	 * The file is taken back. After a moment the kernel removes the memory, and a
	 * program that still reads it is stopped (rule R10).
	 */
	void let_go()
	{
		file = { };
		_copy.destruct();
		why = Word::TAKEN_BACK;
	}
};


/* what is in the window */
struct Viewer::Page : Top_level_dialog
{
	static constexpr unsigned ROWS = 30;

	using Line = String<Text::ROOM + 1>;

	Loan const &_loan;

	/* where the first row in the window starts, now and when the end is shown */
	size_t _top  = 0;
	size_t _last = Text::text_up(_loan.file, _loan.file.length, ROWS);

	Page(Loan const &loan) : Top_level_dialog("viewer"), _loan(loan) { }

	bool can_go_up()   const { return _top > 0; }
	bool can_go_down() const { return _top < _last; }

	void up(unsigned rows) {
		_top = Text::text_up(_loan.file, _top, rows); }

	void down(unsigned rows) {
		_top = min(Text::text_down(_loan.file, _top, rows), _last); }

	void to_start() { _top = _last = 0; }

	static Id up_id()   { return { "up"   }; }
	static Id down_id() { return { "down" }; }

	/* every line is as wide as a full row, so that the window keeps its size */
	static void _line(auto &s, Line const &text)
	{
		s.template sub_scope<Label>(text, [&] (auto &s) {
			s.attribute("font",   "monospace/regular");
			s.attribute("min_ex", Text::COLUMNS); });
	}

	/* a place to point at. Without words when there is nothing more that way */
	static void _place(auto &s, Id const &id, bool active, Word const what)
	{
		s.template sub_scope<Button>(id, [&] (auto &s) {
			if (active && s.hovered())
				s.attribute("hovered", "yes");
			s.template sub_scope<Label>(active ? word(what) : ""); });
	}

	void view(Scope<> &s) const override
	{
		s.sub_scope<Frame>([&] (Scope<Frame> &s) {
			s.sub_scope<Vbox>([&] (Scope<Frame, Vbox> &s) {

				Text::File const &file = _loan.file;

				_place(s, up_id(), can_go_up(), Word::UP);

				/* only for its light background. It does nothing when pointed at */
				size_t start = _top;
				s.sub_scope<Button>([&] (Scope<Frame, Vbox, Button> &s) {
					s.sub_scope<Vbox>([&] (Scope<Frame, Vbox, Button, Vbox> &s) {

						for (unsigned i = 0; i < ROWS; i++) {
							Text::Row const row = Text::text_row(file, start);
							start = row.next;
							if (i == 0 && !file.length)
								_line(s, word(_loan.why));
							else
								_line(s, Cstring(row.text, row.length));
						}
					});
				});

				_place(s, down_id(), can_go_down(), Word::DOWN);

				_line(s, file.length
				         ? Line(word(Word::BYTES), " ", _top + 1, "-", start, " ",
				                word(Word::OF), " ", file.length)
				         : Line());
			});
		});
	}
};


struct Viewer::Main
{
	/*
	 * The viewer gets no key presses (rule R19). Genode's screen server then gives it
	 * no clicks and no turns of the wheel either, only where the pointer is. So the
	 * user goes up and down by pointing. It begins with ten rows a second, and the
	 * pace doubles every second, so the end of the longest file is about ten seconds
	 * away.
	 */
	static constexpr unsigned PER_SECOND = 10, MAX_ROWS = 1024;

	Env &_env;

	Heap _heap { _env.ram(), _env.rm() };

	Signal_handler<Main> _notice { _env.ep(), *this, &Main::_handle_notice };

	Loan _loan { _env, _notice };
	Page _page { _loan };

	Dialog::Runtime       _runtime { _env, _heap };
	Dialog::Runtime::View _view    { _runtime, _page };

	Timer::Connection _timer { _env };

	bool     _pointer_here = false;
	unsigned _steps        = 0;   /* since the user began to point at the same place */

	Dialog::Runtime::Event_handler<Main> _events { _runtime, *this, &Main::_handle_event };

	void _handle_event(Dialog::Event const &event)
	{
		if (event.event.hover_leave())
			_pointer_here = false;

		if (event.event.absolute_motion()) {
			_pointer_here = true;
			if (!_tick.scheduled())
				_tick.schedule(Microseconds { 1'000'000/PER_SECOND });
		}
	}

	bool _points_at(Id const &id) const
	{
		return _view.if_hovered([&] (Hovered_at const &at) {
			return at.matches<Frame, Vbox, Button>(id); });
	}

	void _handle_tick(Duration)
	{
		bool const up   = _points_at(Page::up_id())   && _page.can_go_up();
		bool const down = _points_at(Page::down_id()) && _page.can_go_down();

		if (up || down) {
			unsigned const rows = min(1u << min(_steps++/PER_SECOND, 31u), MAX_ROWS);
			if (up) _page.up(rows); else _page.down(rows);
			_view.refresh();
		} else
			_steps = 0;

		/* no clock is running while the pointer is elsewhere */
		if (_pointer_here)
			_tick.schedule(Microseconds { 1'000'000/PER_SECOND });
	}

	Timer::One_shot_timeout<Main> _tick { _timer, *this, &Main::_handle_tick };

	void _handle_notice()
	{
		_loan.let_go();
		log("let go of the file");
		_page.to_start();
		_view.refresh();
	}

	Main(Env &env) : _env(env)
	{
		if (_loan.file.length)
			log("shows a file of ", _loan.file.length, " bytes");
		else
			log("has no file to show: ", word(_loan.why));
	}
};


void Component::construct(Genode::Env &env) { static Viewer::Main main(env); }
