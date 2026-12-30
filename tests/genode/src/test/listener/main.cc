/*
 * Test program that takes the place of the document viewer and writes down all input
 * that it gets. It plays a viewer that somebody has taken over and that wants to know
 * what the user types.
 *
 * It has a window as large as the screen, and asks for the focus again and again.
 *
 * Rights: LOG, Timer, Gui with the same settings as the viewer.
 */

#include <base/component.h>
#include <base/log.h>
#include <gui_session/connection.h>
#include <timer_session/connection.h>

namespace Listener {

	using namespace Genode;

	struct Main;
}


struct Listener::Main
{
	Env &_env;

	Timer::Connection _timer { _env };

	Gui::Connection _gui { _env };

	Constructible<Gui::Top_level_view> _view { };

	void _handle_input()
	{
		_gui.input.for_each_event([&] (Input::Event const &event) {

			event.handle_press([&] (Input::Keycode key, Codepoint c) {
				if (key == Input::BTN_LEFT) log("got button");
				else                        log("got key ", c); });

			event.handle_wheel([&] (int, int y) { log("got wheel ", y); });

			event.handle_absolute_motion([&] (int x, int y) {
				log("got pointer ", x, " ", y); });
		});
	}

	Signal_handler<Main> _input_handler { _env.ep(), *this, &Main::_handle_input };

	void _handle_period(Duration) { _gui.focus(_gui.cap()); }

	Timer::Periodic_timeout<Main> _period {
		_timer, *this, &Main::_handle_period, Microseconds { 50'000 } };

	Main(Env &env) : _env(env)
	{
		_gui.input.sigh(_input_handler);
		_gui.buffer({ .area = { 640, 480 }, .alpha = false });
		_view.construct(_gui, Gui::Rect { { 0, 0 }, { 640, 480 } });
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Listener::Main main(env); }
