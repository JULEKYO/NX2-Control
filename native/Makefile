DEVKITPRO ?= /opt/devkitpro
D := $(DEVKITPRO)
CC := $(D)/devkitA64/bin/aarch64-none-elf-gcc
TOOLS := $(D)/tools/bin
LIB := $(D)/libounce
PORT := $(D)/portlibs/switch
CFLAGS := -D__SWITCH__ -D__SWITCH2__ -O2 -g -Wall -Wextra -Werror -fPIE -mtp=soft -mcpu=cortex-a78c+crypto -I$(LIB)/include -I$(PORT)/include
LDFLAGS := -specs=$(LIB)/switch.specs -fPIE -mtp=soft -mcpu=cortex-a78c+crypto -L$(LIB)/lib -L$(PORT)/lib
all: build/NX2-Control.nro
build:
	mkdir -p build
build/NX2-Control.elf: src/main.c src/server.c src/canvas.c src/pairing.c | build
	$(CC) $(CFLAGS) $^ $(LDFLAGS) -lmbedtls -lmbedx509 -lmbedcrypto -lnx -o $@
build/NX2-Control.nacp: | build
	$(TOOLS)/nacptool --create 'NX2 Control (App Test)' 'JULEKYO' 0.1.2 $@
build/NX2-Control.nro: build/NX2-Control.elf build/NX2-Control.nacp
	$(TOOLS)/elf2nro $< $@ --nacp=build/NX2-Control.nacp --icon=$(LIB)/default_icon.jpg
