TARGET  = test-misled_unknown
SRC_CC  = main.cc logic.cc
LIBS    = base

BROKER   = $(LOGIC_INCLUDE)/../../components/src/broker
INC_DIR += $(LOGIC_INCLUDE) $(BROKER)

CC_CXX_OPT += -DWRONG='{ loan, Action(99), id }'

vpath main.cc  $(BROKER)
vpath logic.cc $(PRG_DIR)/..
