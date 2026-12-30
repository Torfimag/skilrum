TARGET  = viewer
SRC_CC  = main.cc
LIBS    = base dialog sandbox

# the Rust code that makes rows of a file, prepared by tools/genode.py
EXT_OBJECTS += $(TEXT_OBJECT)
INC_DIR     += $(TEXT_INCLUDE)
