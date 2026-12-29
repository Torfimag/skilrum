TARGET  = test-lender
SRC_CC  = main.cc
LIBS    = base

# the Rust logic, prepared by tools/genode.py
EXT_OBJECTS += $(LOGIC_OBJECT)
INC_DIR     += $(LOGIC_INCLUDE)
