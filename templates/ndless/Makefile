# make         PROGRAM.tns from every .c, .cpp and .S file here
# make emu     also puts it into the running emulator (Firebird), there in /programs
# make send    also puts it on the real calculator (TO=/games for another folder, which must exist)
NAME = PROGRAM
TO = /
CFLAGS = -Wall -Wextra -marm -Os
LDFLAGS =
# drawn for the CX II's screen; an old program with SCREEN_BASE_ADDRESS needs this line empty
ZEHNFLAGS = --uses-lcd-blit true

SRC = $(shell find . -name .direnv -prune -o \( -name '*.c' -o -name '*.cpp' -o -name '*.S' \) -print)
OBJ = $(addsuffix .o,$(basename $(SRC)))

$(NAME).tns: $(OBJ)
	nspire-ld $^ -o $(NAME).elf $(LDFLAGS)
	genzehn --input $(NAME).elf --output $(NAME).zehn --name "$(NAME)" $(ZEHNFLAGS)
	make-prg $(NAME).zehn $@

%.o: %.c
	nspire-gcc $(CFLAGS) -MMD -c $< -o $@
%.o: %.cpp
	nspire-g++ $(CFLAGS) -MMD -c $< -o $@
%.o: %.S
	nspire-as -c $< -o $@
-include $(OBJ:.o=.d)

send: $(NAME).tns
	nspire put $< --to $(TO) --replace

emu: $(NAME).tns # 3334 is Firebird's port for remote debugging, on by default
	@bash -c 'printf "ln st /programs\nln s %s\n" "$(abspath $<)" >/dev/tcp/127.0.0.1/3334' || { echo "Firebird is not running"; exit 1; }

clean:
	rm -f $(OBJ) $(OBJ:.o=.d) $(NAME).elf $(NAME).zehn $(NAME).tns
.PHONY: emu send clean
