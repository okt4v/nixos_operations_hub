# make         PROGRAM.tns from every .c, .cpp and .S file here
# make send    also puts it on the calculator (TO=/games for another folder, which must exist)
NAME = PROGRAM
TO = /
CFLAGS = -Wall -Wextra -marm -Os
LDFLAGS =

SRC = $(shell find . -name .direnv -prune -o \( -name '*.c' -o -name '*.cpp' -o -name '*.S' \) -print)
OBJ = $(addsuffix .o,$(basename $(SRC)))

$(NAME).tns: $(OBJ)
	nspire-ld $^ -o $(NAME).elf $(LDFLAGS)
	genzehn --input $(NAME).elf --output $(NAME).zehn --name "$(NAME)"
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

clean:
	rm -f $(OBJ) $(OBJ:.o=.d) $(NAME).elf $(NAME).zehn $(NAME).tns
.PHONY: send clean
