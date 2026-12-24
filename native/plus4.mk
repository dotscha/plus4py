# Builds the plus4emu shared library with the plus4py extension.
# docker/build_lib.sh sets the variables below for each target (zig).

P4      ?= ../build/plus4emu
SNDFILE ?= ../build/sndfile
OBJ     ?= ../build/obj
LIB     ?= $(OBJ)/libplus4emu.so

CC      ?= gcc
CXX     ?= g++
FLAGS    = -O2 -fPIC -fvisibility=hidden -ffast-math -fomit-frame-pointer \
           -DHAVE_STDINT_H -I$(P4) -I$(P4)/src -I$(P4)/resid -I$(P4)/plus4lib \
           -I$(SNDFILE)/include $(DEFS)
CFLAGS   = $(FLAGS)
CXXFLAGS = $(FLAGS) -Wno-deprecated-declarations
DEFS    ?=
LDFLAGS ?= -shared
LIBS    ?= $(SNDFILE)/lib/libsndfile.a

SRC = cpu cpuoptbl memory render ted_api ted_init ted_main ted_read ted_snd \
      ted_write vc1541 vc1551 vc1581 via6522 plus4vm vm acia6551 bplist \
      cia8520 d64image disasm display fileio iecdrive mps801 riot6532 \
      snd_conv soundio system tape vc1526 videorec wd177x \
      charconv compress comprlib decompm2
RESID = dac envelope extfilt filter pot sid version voice wave

OBJS = $(SRC:%=$(OBJ)/src/%.o) $(OBJ)/src/dotconf.o \
       $(RESID:%=$(OBJ)/resid/%.o) $(OBJ)/plus4ext.o

$(LIB): $(OBJS)
	$(CXX) $(LDFLAGS) -o $@ $(OBJS) $(LIBS)

$(OBJ)/src/%.o: $(P4)/src/%.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(OBJ)/src/%.o: $(P4)/src/%.c
	@mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c $< -o $@

$(OBJ)/resid/%.o: $(P4)/resid/%.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(OBJ)/plus4ext.o: plus4ext.cpp $(P4)/plus4lib/plus4api.cpp
	@mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) -c $< -o $@

clean:
	rm -rf $(OBJ)

.PHONY: clean
