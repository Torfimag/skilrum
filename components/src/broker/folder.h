/*
 * The folder with the user's files. The only place where the broker reads from it.
 *
 * The folder is a file system of its own, so there is nothing outside it. The session is
 * for reading, and nobody else has one to this folder (rule R6). All this is set up in the
 * configuration, see docs/rattighetskarta.md.
 */

#ifndef _FOLDER_H_
#define _FOLDER_H_

#include <base/allocator_avl.h>
#include <base/heap.h>
#include <file_system_session/connection.h>
#include <timer_session/connection.h>

namespace Broker {

	using namespace Genode;

	namespace Fs = File_system;

	struct Folder;
}


struct Broker::Folder : Noncopyable
{
	/*
	 * The file that is lent, until there is a file picker (P3.1). The name is a part of
	 * the program, so that no name is ever written in a configuration (rule R7).
	 */
	static constexpr char const *NAME = "document", *PATH = "/document";

	/* how much is read at a time, and what the file server needs besides that */
	static constexpr size_t PART = 32*1024, QUEUES = 8*1024;

	/* how long the file server may take to read a part. Usually it takes a millisecond */
	static constexpr uint64_t PATIENCE_MS = 1000;

	enum class Read { DONE, FAILED, NO_ANSWER };

	/* what the file server says about the file. All is zero if it is not there */
	struct Found { bool exists, ordinary; Fs::file_size_t size; };

	/*
	 * The calls that open something are the ones in 'Session_client'. Those in
	 * 'Connection' give the file server more and more memory for as long as it asks.
	 */
	using Client = Fs::Session_client;
	using Packet = Fs::Packet_descriptor;

	Env               &_env;
	Timer::Connection &_timer;

	Heap          _heap  { _env.ram(), _env.rm() };
	Allocator_avl _alloc { &_heap };

	/* 'false' makes the session one for reading only */
	Fs::Connection _fs { _env, _alloc, "documents -> /", false, PART + QUEUES };

	/* memory shared with the file server, where it puts what it reads. Always the same */
	Fs::Session::Tx::Source::Alloc_packet_result const _shared {
		_fs.tx()->alloc_packet_attempt(PART) };

	void _handle_answer() { }   /* it is enough that the program wakes up */

	Io_signal_handler<Folder> _answer { _env.ep(), *this, &Folder::_handle_answer };

	/* closes what was opened, whatever happens in between */
	struct Opened : Noncopyable
	{
		Fs::Session          &_fs;
		Fs::Node_handle const _handle;

		Opened(Fs::Session &fs, Fs::Node_handle handle) : _fs(fs), _handle(handle) { }

		~Opened() { try { _fs.close(_handle); } catch (...) { } }
	};

	Folder(Env &env, Timer::Connection &timer) : _env(env), _timer(timer) {
		_fs.sigh(_answer); }

	Found find()
	{
		try {
			Fs::Node_handle const node = _fs.Client::node(PATH);
			Opened          const opened { _fs, node };
			Fs::Status      const status = _fs.status(node);

			return { true, status.type == Fs::Node_type::CONTINUOUS_FILE, status.size };
		}
		catch (...) { return { }; }
	}

	/*
	 * Ask for at most 'most' bytes and wait for them. 'length' is how many came. It is 0
	 * at the end of the file.
	 */
	Read _read_part(Fs::File_handle file, Fs::seek_off_t at, size_t most, size_t &length)
	{
		Fs::Session::Tx::Source &tx = *_fs.tx();

		_shared.with_result(
			[&] (Packet const &p) { tx.submit_packet(Packet(p, file, Packet::READ, most, at)); },
			[&] (auto)            { });

		if (_shared.failed())
			return Read::FAILED;

		/*
		 * The wait below ends every time anything happens, and at the latest when 'init'
		 * asks if this program is alive. It is answered from in there.
		 */
		uint64_t const start = _timer.elapsed_ms();
		while (!tx.ack_avail()) {
			if (_timer.elapsed_ms() - start > PATIENCE_MS)
				return Read::NO_ANSWER;
			_env.ep().wait_and_dispatch_one_io_signal();
		}

		Packet const answer = tx.get_acked_packet();
		length = answer.length();
		return answer.succeeded() && length <= most ? Read::DONE : Read::FAILED;
	}

	/*
	 * Read the whole file to 'to', which has room for 'size' bytes. It fails if the file
	 * is shorter or longer than that. After NO_ANSWER nothing more can be read, because the
	 * answer may still come.
	 */
	Read read(char *to, size_t const size)
	{
		try {
			Fs::Dir_handle  const dir  = _fs.Client::dir("/", false);
			Opened          const dir_opened  { _fs, dir };
			Fs::File_handle const file = _fs.Client::file(dir, NAME, Fs::READ_ONLY, false);
			Opened          const file_opened { _fs, file };

			char const * const shared = _shared.convert<char const *>(
				[&] (Packet const &p) { return _fs.tx()->packet_content(p); },
				[&] (auto)            { return nullptr; });

			size_t length = 0;
			for (size_t at = 0; at < size; at += length) {

				Read const result = _read_part(file, at, min(PART, size - at), length);
				if (result != Read::DONE)
					return result;

				if (length == 0)
					return Read::FAILED;   /* the file is shorter */

				memcpy(to + at, shared, length);
			}

			Read const result = _read_part(file, size, 1, length);
			if (result == Read::DONE && length != 0)
				return Read::FAILED;       /* the file is longer */

			return result;
		}
		catch (...) { return Read::FAILED; }
	}
};

#endif /* _FOLDER_H_ */
