.DEFAULT_GOAL := help

PIO      ?= pio
FW_DIR   := firmware
PIO_ENV  ?= lilygo-t-display-s3-amoled-v2
BAUD     ?= 115200
PORT     ?=
SERVOS   ?= 1

UPLOAD_PORT_FLAG  := $(if $(PORT),--upload-port $(PORT),)
MONITOR_PORT_FLAG := $(if $(PORT),--port $(PORT),)
SERVO_ENV_FLAG    := $(if $(filter 0,$(SERVOS)),PLATFORMIO_BUILD_FLAGS="-DTIM_SERVOS_ENABLED=0",)

.PHONY: help build build-no-servos upload buildfs uploadfs flash-all clean erase size \
        monitor logs devices faces-preview faces-gifs cad cad-verify render

help: ## Show this help menu
	@awk 'BEGIN {FS = ":.*## "; printf "\n\033[1mTIM — Project Commands\033[0m\n"} \
		/^##@/ { printf "\n\033[1;36m%s\033[0m\n", substr($$0, 5); next } \
		/^[a-zA-Z0-9_-]+:.*## / { printf "  \033[32m%-16s\033[0m %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
	@printf "\n\033[1mOptional overrides:\033[0m\n"
	@printf "  PORT=/dev/ttyACM0   Select USB serial port explicitly\n"
	@printf "  SERVOS=0            Disable servo PWM for display-only bench tests\n"
	@printf "  BAUD=115200         Override serial monitor baud rate\n\n"

##@ Firmware (PlatformIO)

build: ## Compile ESP32-S3 firmware (use SERVOS=0 for display-only test)
	$(SERVO_ENV_FLAG) $(PIO) run -d $(FW_DIR) -e $(PIO_ENV)

build-no-servos: ## Compile display-only firmware (TIM_SERVOS_ENABLED=0)
	PLATFORMIO_BUILD_FLAGS="-DTIM_SERVOS_ENABLED=0" $(PIO) run -d $(FW_DIR) -e $(PIO_ENV)

upload: ## Build and flash firmware to the LilyGO T-Display-S3 AMOLED
	$(SERVO_ENV_FLAG) $(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t upload $(UPLOAD_PORT_FLAG)

buildfs: ## Pack firmware/data/ (40 GIFs) into LittleFS image
	$(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t buildfs

uploadfs: ## Upload LittleFS filesystem (all face GIFs) to the board
	$(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t uploadfs $(UPLOAD_PORT_FLAG)

flash-all: upload uploadfs monitor ## Flash firmware + LittleFS GIFs, then open serial monitor

size: ## Show detailed Flash/RAM usage breakdown
	$(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t size

clean: ## Clean PlatformIO build artifacts
	$(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t clean

erase: ## Erase entire ESP32-S3 flash (clean slate before reflashing)
	$(PIO) run -d $(FW_DIR) -e $(PIO_ENV) -t erase $(UPLOAD_PORT_FLAG)

##@ Serial & Device

monitor: ## Open interactive USB serial CLI & logs (Ctrl+C to exit)
	$(PIO) device monitor -d $(FW_DIR) -b $(BAUD) $(MONITOR_PORT_FLAG)

logs: ## Open timestamped, colorized serial logs (Ctrl+C to exit)
	$(PIO) device monitor -d $(FW_DIR) -b $(BAUD) $(MONITOR_PORT_FLAG) --filter time --filter colorize

devices: ## List connected USB serial devices
	$(PIO) device list

##@ Face GIFs

faces-preview: ## Render Samurai Jack face contact sheets & close-up PNGs
	python3 assets/faces/build_gifs.py --preview

faces-gifs: ## Bake all 40 animated 536x240 AMOLED GIFs into firmware/data/gifs/
	python3 assets/faces/build_gifs.py --gifs

##@ CAD & Renders

cad: ## Build parametric FreeCAD assembly + STL/STEP
	flatpak run --command=freecadcmd org.freecad.FreeCAD cad/build_tim.py

cad-verify: ## Run FreeCAD solid, envelope, and multi-pose interference checks
	flatpak run --command=freecadcmd org.freecad.FreeCAD cad/verify.py

render: ## Render Blender studio views into renders/
	flatpak run org.blender.Blender --background --python blender/render_tim.py
