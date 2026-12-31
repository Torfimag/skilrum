/*
 * Feeds the Rust code that makes rows of a file with random files, through the C++
 * header and outside Genode. The checks are written from text.h.
 *
 * What is shown is turned back into the file, so nothing can be lost or invented.
 */

#include "common.h"

#include "../../boundary/text/include/text.h"

using std::string;


/* the code at 'i' in the text as the bytes it stands for, or nothing if it is none */
static string code_at(string const &text, size_t i, size_t &length)
{
	string bytes;
	if (text[i] != '\\' || i + 4 >= text.size() || text[i + 2] != '{') return bytes;
	size_t const end = text.find('}', i);
	if (end == string::npos) return bytes;
	unsigned const number = (unsigned)strtoul(text.substr(i + 3, end - i - 3).c_str(), nullptr, 16);
	if      (text[i + 1] == 'u') append_utf8(bytes, number);
	else if (text[i + 1] == 'x') bytes.push_back((char)number);
	length = end + 1 - i;
	return bytes;
}


/* the bytes of the file that a row was made of must be what it shows */
static void check_row(string const &file, string const &text)
{
	size_t at = 0, column = 0;

	for (size_t i = 0; i < text.size(); ) {

		CHECK(at < file.size());
		size_t length = 0;
		string const code = code_at(text, i, length);

		/* what looks like a code may also be in the file, and then begins with '\\' */
		if (!code.empty() && file.compare(at, code.size(), code) == 0) {
			at += code.size(); i += length; column += length;
		}
		else if (file[at] == '\t') {
			do { CHECK(text[i] == ' '); i++; column++; } while (column % 8);
			at++;
		}
		else if (file.compare(at, 2, "\xc2\xa0") == 0) {
			CHECK(text[i] == ' '); i++; column++; at += 2;
		}
		else {
			do {
				CHECK(text[i] == file[at]);
				i++; at++;
			} while (i < text.size() && ((unsigned char)text[i] & 0xc0) == 0x80);
			column++;
		}
	}
	CHECK(column <= Text::COLUMNS);

	/* all that may be left is the end of the line */
	string const rest = file.substr(at);
	CHECK(rest.empty() || rest == "\n" || rest == "\r\n");
}


extern "C" int LLVMFuzzerTestOneInput(uint8_t const *data, size_t size)
{
	static Buffer buffer;

	/* the input is a copy as it comes from the broker, whatever is in it */
	char *copy = buffer.place(size);
	memcpy(copy, data, size);

	Text::File const file = Text::text_open(copy, size);

	uint32_t header[2] { };
	if (size >= Text::HEADER)
		memcpy(header, data, sizeof(header));
	bool const right = size >= Text::HEADER && header[0] == 1
	                && header[1] <= size - Text::HEADER;

	CHECK((file.start != nullptr) == right);
	if (!right) return 0;

	CHECK(file.start == copy + Text::HEADER && file.length == header[1]);

	unsigned long rows = 0, start = 0, before = 0;
	while (start < file.length) {
		Text::Row const row = Text::text_row(file, start);
		CHECK(row.next > start && row.next <= file.length && row.length <= Text::ROOM);
		check_row(string(file.start + start, row.next - start), string(row.text, row.length));
		CHECK(Text::text_down(file, start, 1) == row.next);
		CHECK(Text::text_up(file, row.next, 1) == start);
		before = start;
		start  = row.next;
		rows++;
	}
	CHECK(Text::text_down(file, 0, rows) == file.length);
	CHECK(Text::text_up(file, file.length, rows) == 0);
	CHECK(!rows || Text::text_down(file, 0, rows - 1) == before);

	/* a place that is not the start of a row must do no harm */
	unsigned long const odd = size > 9 ? data[9]*7ul : 0;
	CHECK(Text::text_up  (file, odd, 3) <= file.length);
	CHECK(Text::text_down(file, odd, 3) <= file.length);
	CHECK(Text::text_row(file, odd).length <= Text::ROOM);
	return 0;
}
