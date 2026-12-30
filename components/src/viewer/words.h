/*
 * Every word that the viewer shows. The program itself refers to them by name, so
 * that they can be changed or translated without touching it.
 */

#ifndef _WORDS_H_
#define _WORDS_H_

namespace Viewer {

	enum class Word { NO_FILE, UNREADABLE, EMPTY, TAKEN_BACK, UP, DOWN, BYTES, OF };

	static inline char const *word(Word word)
	{
		switch (word) {
		case Word::NO_FILE:    return "No file.";
		case Word::UNREADABLE: return "The file could not be read.";
		case Word::EMPTY:      return "The file is empty.";
		case Word::TAKEN_BACK: return "The file has been taken back.";
		case Word::UP:         return "Point here to go up";
		case Word::DOWN:       return "Point here to go down";
		case Word::BYTES:      return "Bytes";
		case Word::OF:         return "of";
		}
		return "";
	}
}

#endif /* _WORDS_H_ */
