/*
 * Test program that writes down what Genode says about the programs that run.
 *
 * It writes this in the log, for tools/rights.py to read:
 *
 *   report L / | ... / end report        what an init reports about its programs. L says
 *                                        which init. Each line of the report comes after
 *                                        "| ".
 *   same L                               the report says what the last one said
 *   threads / thread ... / end threads   where the kernel has put every thread that there
 *                                        is, and with what priority
 *
 * An init reports again every second, because the numbers for used memory have changed.
 * Only a report where something else has changed is written in full. The threads are looked at
 * every time that a report comes, and written when they are not as the last time.
 *
 * Rights: LOG, TRACE (sees every thread in the computer).
 * Offers: Report.
 */

#include <base/attached_ram_dataspace.h>
#include <base/component.h>
#include <base/heap.h>
#include <base/log.h>
#include <report_session/report_session.h>
#include <root/component.h>
#include <trace_session/connection.h>

namespace Recorder {

	using namespace Genode;

	struct Sum;
	struct Threads;
	struct Session_component;
	struct Root;
	struct Main;
}


/* FNV-1a, to see if something is as it was */
struct Recorder::Sum
{
	uint64_t value = 0xcbf29ce484222325ull;

	void add(char const *text, size_t length)
	{
		for (size_t i = 0; i < length; i++)
			value = (value ^ uint8_t(text[i]))*0x100000001b3ull;
	}
};


struct Recorder::Threads : Noncopyable
{
	static constexpr size_t BUFFER = 64*1024;

	Trace::Connection _trace;

	uint64_t _last = 0;

	Threads(Env &env) : _trace(env, 128*1024, BUFFER) { }

	static void _with_line(Trace::Subject_info const &info, auto const &fn)
	{
		Affinity::Location const at = info.affinity();

		fn(String<400>("thread ", info.session_label(), " | ", info.thread_name(),
		               " | at ", at.xpos(), " ", at.ypos(),
		               " | size ", at.width(), " ", at.height(),
		               " | priority ", info.execution_time().priority,
		               " | ", Trace::Subject_info::state_name(info.state())));
	}

	void write_if_changed()
	{
		Sum sum { };
		auto const found = _trace.for_each_subject_info(
			[&] (Trace::Subject_id, Trace::Subject_info const &info) {
				_with_line(info, [&] (auto const &line) {
					sum.add(line.string(), line.length()); }); });

		if (found.count >= found.limit)
			error("there is not room for all threads");

		if (sum.value == _last)
			return;

		_last = sum.value;
		log("threads");
		_trace.for_each_subject_info(
			[&] (Trace::Subject_id, Trace::Subject_info const &info) {
				_with_line(info, [&] (auto const &line) { log(line); }); });
		log("end threads");
	}
};


struct Recorder::Session_component : Rpc_object<Report::Session>
{
	using Name = String<80>;

	Env       &_env;
	Threads   &_threads;
	Name const _name;

	Attached_ram_dataspace _shared;
	Attached_ram_dataspace _copy { _env.ram(), _env.rm(), _shared.size() };

	size_t   _length = 0;
	uint64_t _last   = 0;

	/* the init must not have to wait while the report is written */
	Signal_handler<Session_component> _written {
		_env.ep(), *this, &Session_component::_handle_report };

	Session_component(Env &env, Threads &threads, Name const &name, size_t size)
	: _env(env), _threads(threads), _name(name), _shared(env.ram(), env.rm(), size) { }

	void _for_each_line(auto const &fn) const
	{
		char const * const text = _copy.local_addr<char const>();

		for (size_t start = 0, at = 0; at < _length; at++)
			if (text[at] == '\n') {
				fn(text + start, at - start);
				start = at + 1;
			}
	}

	/* a line that says how much memory or how many capabilities a program has used */
	static bool _about_use(char const *line, size_t length)
	{
		size_t at = 0;
		while (at < length && line[at] == ' ')
			at++;

		auto begins_with = [&] (char const *word) {
			size_t const n = strlen(word);
			return at + n <= length && !memcmp(line + at, word, n); };

		return begins_with("+ ram ") || begins_with("+ caps ");
	}

	void _handle_report()
	{
		Sum sum { };
		_for_each_line([&] (char const *line, size_t length) {
			if (!_about_use(line, length))
				sum.add(line, length); });

		if (sum.value != _last) {
			_last = sum.value;
			log("report ", _name);
			_for_each_line([&] (char const *line, size_t length) {
				log("| ", Cstring(line, length)); });
			log("end report");
		} else
			log("same ", _name);

		_threads.write_if_changed();
	}

	Dataspace_capability dataspace() override { return _shared.cap(); }

	void submit(size_t length) override
	{
		_length = min(length, _copy.size());
		memcpy(_copy.local_addr<char>(), _shared.local_addr<char const>(), _length);
		_written.local_submit();
	}

	void response_sigh(Signal_context_capability) override { }

	size_t obtain_response() override { return 0; }
};


struct Recorder::Root : Root_component<Session_component>
{
	Env     &_env;
	Threads &_threads;

	Root(Env &env, Allocator &alloc, Threads &threads)
	: Root_component(env.ep(), alloc), _env(env), _threads(threads) { }

	Create_result _create_session(char const *args) override
	{
		size_t const size = Arg_string::find_arg(args, "buffer_size").ulong_value(4096);

		return _alloc_obj(_env, _threads, label_from_args(args).string(), size);
	}
};


struct Recorder::Main
{
	Env &_env;

	Threads     _threads { _env };
	Sliced_heap _heap    { _env.ram(), _env.rm() };
	Root        _root    { _env, _heap, _threads };

	Main(Env &env) : _env(env)
	{
		_env.parent().announce(_env.ep().manage(_root));
		log("ready");
	}
};


void Component::construct(Genode::Env &env) { static Recorder::Main main(env); }
