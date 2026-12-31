TARGET  = test-misled_early
SRC_CC  = main.cc logic.cc
LIBS    = base

BROKER   = $(LOGIC_INCLUDE)/../../components/src/broker
INC_DIR += $(LOGIC_INCLUDE) $(BROKER)

CC_CXX_OPT += -DWRONG='{ loan, Action::SHOW_REMOVED, id }'

vpath main.cc  $(BROKER)
vpath logic.cc $(PRG_DIR)/..
