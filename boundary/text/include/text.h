/*
 * How the viewer turns a file into rows of text.
 *
 * Only the viewer uses this, and the viewer is not trusted. It is not a part of the
 * file broker or the file picker, which use logic.h.
 *
 * Must agree with boundary/text/src/lib.rs. A test there compares the numbers.
 * Uses no other header, because Genode does not have the standard ones.
 */

#ifndef _TEXT_H_
#define _TEXT_H_

namespace Text {

	/* the most characters in a row, and the most bytes. Genode's label takes 199 */
	static constexpr unsigned long COLUMNS = 80, ROOM = 192;

	/* the longest file, and the version and the length that come before it */
	static constexpr unsigned long MAX_FILE = 1024*1024, HEADER = 8;

	/*
	 * A file inside a copy from the broker. It belongs to the broker and nobody
	 * copies it. Once the copy is detached, nothing here may be used any more.
	 */
	struct File { char const *start; unsigned long length; };

	/*
	 * 'text' is UTF-8 without line feeds, and has no zero at the end.
	 * 'next' is where the next row starts, as the number of bytes before it.
	 */
	struct Row { unsigned long next, length; char text[ROOM]; };

	extern "C" {

		/*
		 * Find the file in a copy. 'start' is null if the copy is not as it
		 * should. 'size' is how much memory there really is.
		 */
		File text_open(char const *copy, unsigned long size);

		Row text_row(File, unsigned long start);

		/* where the row starts that is this many rows above or below */
		unsigned long text_up  (File, unsigned long start, unsigned long rows);
		unsigned long text_down(File, unsigned long start, unsigned long rows);
	}

	static_assert(sizeof(unsigned long) == sizeof(void *));
	static_assert(sizeof(File) == 16 && sizeof(Row) == 16 + ROOM);
}

#endif /* _TEXT_H_ */
