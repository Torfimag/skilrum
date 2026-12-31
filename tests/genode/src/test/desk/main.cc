/*
 * Test program that plays the screen, the mouse, the keyboard and the user.
 *
 * It sees what a person in front of the screen would see, and writes it in the log
 * for tools/screen.py to read. No drivers are needed, and nobody can disturb.
 *
 * Config: width and height of the screen, and then what to do, in order:
 *
 *   + picture | name: a      wait until the picture has been still for half a second,
 *                            and write it. Black is not counted as a picture.
 *             | new: yes     first wait until it is another one than the last
 *   + point   | x: | y:      move the pointer
 *   + press, + release       the left mouse button
 *   + wheel   | by: -3       turn the wheel. Less than zero is towards the user
 *   + type    | text: abc    press and release a key for each character
 *   + wait    | ms: 300
 *
 * A picture is written with one bit for each pixel, set if it is more than half as
 * light as the lightest one in the same row. The background of a window gets a little
 * darker further down, and this way that does not matter. A row that is all black is
 * left out.
 *
 * Rights: LOG, Timer, Capture (sees the whole screen), Event (is the mouse and the
 * keyboard).
 */

#include <base/attached_dataspace.h>
#include <base/attached_rom_dataspace.h>
#include <base/component.h>
#include <base/log.h>
#include <capture_session/connection.h>
#include <event_session/connection.h>
#include <timer_session/connection.h>
#include <util/reconstructible.h>

namespace Desk {

	using namespace Genode;

	using Name = String<32>;
	using Text = String<64>;

	struct Main;
}


struct Desk::Main
{
	static constexpr unsigned STILL    = 5;     /* times the same, 100 ms apart    */
	static constexpr unsigned PATIENCE = 300;   /* times, before it gives up       */

	Env &_env;

	Attached_rom_dataspace _config { _env, "config" };

	unsigned const _w = _config.node().attribute_value("width",  640u);
	unsigned const _h = _config.node().attribute_value("height", 480u);

	Timer::Connection   _timer  { _env };
	Capture::Connection _screen { _env };
	Event::Connection   _input  { _env };

	Constructible<Attached_dataspace> _pixels { };

	uint64_t _last = 0;

	Capture::Pixel _pixel(unsigned x, unsigned y) const {
		return _pixels->local_addr<Capture::Pixel const>()[y*_w + x]; }

	unsigned _light(unsigned x, unsigned y) const
	{
		Capture::Pixel const p = _pixel(x, y);
		return p.r() + p.g() + p.b();
	}

	/* a number for the picture, and 0 if it is black */
	uint64_t _look()
	{
		_screen.capture_at({ 0, 0 });

		uint64_t sum = 0;
		bool black = true;
		for (unsigned y = 0; y < _h; y++)
			for (unsigned x = 0; x < _w; x++) {
				uint32_t const value = _pixel(x, y).pixel & 0xffffff;
				black &= !value;
				sum = (sum ^ value)*0x100000001b3ull + 1;
			}
		return black ? 0 : sum;
	}

	void _write(Name const &name)
	{
		static char const * const digits = "0123456789abcdef";

		log("picture ", name, " ", _w, " ", _h);
		for (unsigned y = 0; y < _h; y++) {
			unsigned lightest = 0;
			for (unsigned x = 0; x < _w; x++)
				lightest = max(lightest, _light(x, y));

			char row[256] { };
			for (unsigned x = 0; x + 3 < _w && x/4 < sizeof(row) - 1; x += 4) {
				unsigned four = 0;
				for (unsigned i = 0; i < 4; i++)
					four = four << 1 | (_light(x + i, y)*2 > lightest);
				row[x/4] = digits[four];
			}
			if (lightest)
				log("row ", y, " ", Cstring(row));
		}
		log("end ", name);
	}

	void _picture(Node const &step)
	{
		Name const name = step.attribute_value("name", Name());
		bool const other = step.attribute_value("new", false);

		uint64_t now = 0;
		for (unsigned still = 0, tries = 0; still < STILL; tries++) {
			if (tries == PATIENCE) {
				log("no picture ", name);
				return;
			}
			uint64_t const next = _look();
			bool const usable = next && !(other && next == _last);
			still = (usable && next == now) ? still + 1 : 0;
			now   = next;
			_timer.msleep(100);
		}
		_last = now;
		_write(name);
	}

	void _send(Input::Event const &event) {
		_input.with_batch([&] (Event::Session_client::Batch &batch) {
			batch.submit(event); }); }

	void _type(Text const &text)
	{
		for (char const *c = text.string(); *c; c++) {
			_send(Input::Press_char { Input::KEY_A, Codepoint { (uint32_t)*c } });
			_send(Input::Release    { Input::KEY_A });
		}
	}

	void _do(Node const &step)
	{
		auto number = [&] (char const *name) { return step.attribute_value(name, 0); };

		if (step.has_type("picture")) _picture(step);
		if (step.has_type("point"))   _send(Input::Absolute_motion { number("x"), number("y") });
		if (step.has_type("press"))   _send(Input::Press   { Input::BTN_LEFT });
		if (step.has_type("release")) _send(Input::Release { Input::BTN_LEFT });
		if (step.has_type("wheel"))   _send(Input::Wheel { 0, number("by") });
		if (step.has_type("type"))    _type(step.attribute_value("text", Text()));
		if (step.has_type("wait"))    _timer.msleep(step.attribute_value("ms", (uint64_t)0));
	}

	Main(Env &env) : _env(env)
	{
		_screen.buffer({ .px = { _w, _h }, .mm = { }, .viewport = { { 0, 0 }, { _w, _h } } });
		_pixels.construct(_env.rm(), _screen.dataspace());

		log("ready");
		_config.node().for_each_sub_node([&] (Node const &step) { _do(step); });
		log("done");
	}
};


void Component::construct(Genode::Env &env) { static Desk::Main main(env); }
