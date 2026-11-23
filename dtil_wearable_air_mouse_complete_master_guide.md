# Wearable Gesture-Controlled Air-Mouse — Complete Solo Master Guide

**Official Topic Name:** Design and Development of a Wearable Sensor-Based Air-Mouse (*Gesture-Controlled Wired Air-Mouse Using Flex/Tactile Sensors and Gyroscope*)  
**Course:** SPPU Design Thinking & IDEA Lab (DTIL) — MMIT Pune  
**Mode:** Solo Final Build (Target Submission: **Wednesday, 1:30 PM**)  
**Wireless Contingency Rule (90/10 Plan):** Final build is **wired via Mini-USB** (zero lag, no battery weight/heat). The $2.4\text{ GHz}$ nRF24L01 wireless dongle is strictly kept as a last-resort backup *only* if the professor explicitly rejects a wired setup.

---

## 1. Quick Answers to Your Questions (Plain English)

### A. Why do you need a Female Header Strip?
Your Arduino Pro Micro comes with loose metal pins (**male headers**) that you solder onto the board so it can plug into your breadboard for testing.  
* If you later solder those Pro Micro pins *directly* onto your permanent Zero PCB on Monday, the Arduino is stuck there forever. If a solder joint shorts or the board dies, you ruin the whole board.
* A **Female Header Strip** (just like the black socket rows on an Arduino Uno) costs ₹10–₹15. You solder the female sockets onto the Zero PCB, and your Pro Micro simply **plugs in and pulls out** cleanly like a cartridge.

### B. How does the Mini-USB PC Connection work?
> *"The Mini-USB data cable powers the board and sends zero-lag inputs directly to your laptop."*

One single USB cable does **two jobs simultaneously**:
1. **Power (Laptop $\rightarrow$ Arduino):** Your laptop's USB port sends $5\text{V}$ electricity down the cable into the Pro Micro, which also powers the MPU6050 and sensors on your hand. That is why you need **zero batteries** and get **zero overheating**.
2. **Data (Arduino $\rightarrow$ Laptop):** That exact same cable carries your wrist tilt, clicks, and shortcuts back to the laptop over copper wires with $0\text{ ms}$ wireless lag. Because the Pro Micro uses the **ATmega32U4** chip, Windows instantly recognizes it as a real plug-and-play USB mouse and keyboard—no custom drivers needed.

> **Important Cable Check:** Your Pro Micro has a **Mini-USB** port (the slightly thicker, trapezoidal older USB connector—not Micro-USB or Type-C). Take the Arduino physically to the shop today so you buy the exact **Mini-USB 5-pin Data Cable** (avoid "charge-only" cables that lack internal data wires).

### C. Belt Loop Slots vs. a 3D-Printed Spring Clip
A **spring clip** (like on a walkie-talkie) is a thin, L-shaped plastic tongue sticking off the back of the box. In 3D-printed PLA plastic, thin clips snap in half as soon as you flex them onto jeans.

**Belt Loop Slots** are simply two thick, vertical rectangular slits built into the back wall of the box—just like the loops on a watch strap or tool pouch. You slide your jeans belt (or a Velcro strap) straight through both slots:

```text
  Side/Back View of Hip Box (Unbreakable Belt Loop):

          +-------------------------+
          |      3D-Printed Box     |
          +----+---------------+----+
               |   [Slot 1]    |      <-- Belt goes IN here
        =======+===============+=======  <-- Your jeans belt / Velcro strap
               |   [Slot 2]    |      <-- Belt comes OUT here
               +---------------+
```

No bending plastic, nothing to snap, and super easy for Claude to generate in OpenSCAD.

### D. Hip Module Cutouts: What Goes IN, What STAYS INSIDE, What Goes OUT
You are **skipping a 3D-printed hand shell** (just tape + Velcro the hand sensors cleanly onto a Velcro wrist/hand strap). You are only 3D-printing the **Hip Box**. Here is its exact physical layout:

```text
   [FROM HAND MODULE]
   8-Core CAT5/6 Cable (Arm Loom)
            |
            v   <-- PORT 1 (INPUT): 1x Round Hole (~7 mm) + Zip-Tie Strain Relief
   +-----------------------------------+
   |            HIP BOX                |
   |  (STAYS PROTECTED INSIDE):        |
   |   - Zero PCB (cut to fit)         |
   |   - Female Header Strips          |
   |   - Arduino Pro Micro (plugged in)|
   |   - 2x 10k Ohm Resistors          |
   |   - Soldered CAT6 wire joints     |
   +-----------------------------------+
            |   <-- PORT 2 (OUTPUT): 1x Rectangular Cutout (~12 mm x 9 mm)
            v       aligned straight with the Pro Micro Mini-USB port
   [TO LAPTOP / PC]
   Mini-USB Data Cable (1.5 m - 2 m)
```

* **What comes IN (Top/Side Hole):** The 8-core CAT5/CAT6 cable coming down your arm from the hand strap. Tie a small zip tie around the cable *inside* the box right behind the hole so yanking the arm cable pulls against the plastic wall, never against your solder joints.
* **What STAYS INSIDE:** The Zero PCB, female header sockets, Arduino Pro Micro, $10\text{ k}\Omega$ resistors (if using flex sensors), and all exposed solder connections.
* **What goes OUT (Front/Side Cutout):** Only the **Mini-USB port** of the Pro Micro so you can plug in your Mini-USB data cable running to the laptop.
* **What stays on your HAND (Outside the box):** MPU6050 IMU, click inputs (flex sensor / tactile buttons), and the Mini SPDT pause switch—insulated cleanly with **electrical tape** and secured to a **Velcro strap**.

---

## 2. Project Overview & System Architecture

The **Wearable Gesture-Controlled Air-Mouse** replaces traditional desk mice and laggy webcam hand-trackers with physical motion and finger sensors. To eliminate hand weight and wrist fatigue, the electronics are split into three parts:

1. **Hand Module (Weightless Sensor Array):** Mounted on a Velcro strap on the back of the hand. Contains only the MPU6050 IMU, finger click inputs, and physical pause switch—insulated with electrical tape (no 3D-printed shell needed).
2. **Arm Cable Loom:** A single $1.5\text{ m}$–$2\text{ m}$ flexible **CAT5/CAT6 Ethernet cable** routing all 8 wires cleanly inside one jacket down your sleeve from hand to hip.
3. **Hip Module (The Brain):** A compact 3D-printed box worn on your belt (via belt loop slots) containing the Zero PCB and **Arduino Pro Micro (ATmega32U4)** connected to the laptop via Mini-USB.

---

## 3. Complete Feature Set & All Promised Gestures

### Core Mouse Functions (Tier 1 — Mandatory by Sunday Night)
* **Smooth Mid-Air Cursor Control:** Tilting your wrist up, down, left, or right moves the mouse pointer smoothly using the MPU6050 gyroscope, with a software **deadzone filter** to eliminate natural hand-shake jitter.
* **Left & Right Clicking:** Triggered by bending fingers (flex sensor with bend threshold) or tapping thumb-accessible tactile push buttons—supporting single click, double click, and click-and-hold dragging.
* **Hardware Pause Switch (On/Off):** Flipping the physical SPDT slide switch on your hand immediately freezes cursor movement and clicks so you can type, drink water, or gesture while talking.
* **True Plug-and-Play USB HID:** Recognized instantly by Windows, Linux, or Smart TVs as a standard mouse/keyboard without installing drivers.

### Extra Smart Features & Promised Gestures (Beyond a Normal Mouse)

| Priority | Feature / Gesture | Sensor / Input Used | How It Works (Code Action) |
| :--- | :--- | :--- | :--- |
| **Core** | **Air Cursor Movement** | MPU6050 Gyroscope | Maps wrist tilt velocity to `Mouse.move(dx, dy)` with deadzone smoothing. |
| **Core** | **Left Click / Drag** | Index Flex Sensor (`A0`) or Tactile Button (`Pin 5`) | Sends `Mouse.press(MOUSE_LEFT)` / `Mouse.release()` past bend threshold. |
| **Core** | **Right Click** | Middle Flex Sensor (`A1`) or Tactile Button (`Pin 6`) | Sends `Mouse.press(MOUSE_RIGHT)` / `Mouse.release()`. |
| **Core** | **Physical Pause** | SPDT Slide Switch (`Pin 4`) | When `LOW`, bypasses all mouse/gesture output so cursor stays frozen. |
| **Extra 1 (Must Keep)** | **Instant Workflow Launcher (Double-Flick)** | MPU6050 Accelerometer | Detects 2 rapid wrist flicks $\rightarrow$ sends `Ctrl + Shift + Alt + W` via `Keyboard.h` $\rightarrow$ PC AutoHotkey v2 / Python script opens GitHub, tabs, VS Code/Alacritty. |
| **Extra 2 (NEW — Easy)** | **Easy Window Resizing & Snapping** | Right-Click Hold + Wrist Flick/Tilt (or AHK v2 Macro) | **Option A (Zero PC script):** Sends `Win + Left / Right / Up / Down` to snap/maximize/minimize windows instantly.<br>**Option B (Freehand Resize via AHK v2):** Sends a hold-modifier so you can resize any window smoothly in mid-air just by tilting your wrist—no need to aim at tiny 2-pixel window borders. |
| **Extra 3 (Easy Backup)** | **Air Scroll Mode** | Hold Secondary Button + Tilt Up/Down | Sends vertical scroll wheel ticks via `Mouse.move(0, 0, scrollVal)` (5 lines of code) for reading long PDFs and code. |
| **Extra 4 (Drop First if Tight on Time)** | **Air Volume Control** | Hold Index Flex + Tilt Wrist Up/Down | Sends HID media volume up/down keys. *(Requires switching from standard `Mouse.h`/`Keyboard.h` to NicoHood's `HID-Project` library—cut this first or replace with Air Scroll if Tuesday night runs late.)* |

### Target Users
* **College Teachers & Presenters:** Walk around classrooms while clicking diagrams, scrolling slides, resizing windows, and controlling videos (far beyond a ₹500 laser clicker).
* **Students on Cramped Desks:** Control laptops without mousepad space; lean back and scroll 100-page PDFs or code.
* **Daily PC Users with Wrist Pain (Ergonomics/RSI):** Rest the arm naturally on an armrest to prevent Carpal Tunnel strain.
* **Casual "Lean Back" & Smart TV Users:** Control laptops on beds/laps or Smart TVs from across the room.

---

## 4. Updated Parts List & Pune Price Breakdown (Bulleted)

*(Note: Heat-shrink tubing removed—using electrical tape instead. Prices reflect local Pune shops like Budhwar Peth / Sadashiv Peth.)*

### A. Parts You Already Have / Ordered
* **Arduino Pro Micro (ATmega32U4, $5\text{V}/16\text{ MHz}$, Mini-USB port):** 1 unit — *Already owned* (~₹350–₹450 value; headers need soldering).
* **MPU6050 6-Axis Gyro + Accelerometer Breakout Module:** 1 unit — *Already owned* (~₹100–₹150 value).
* **$10\text{ k}\Omega$ Quarter-Watt Fixed Resistors:** 2+ units — *Already owned* (~₹5–₹10 value; needed for flex sensor voltage divider).
* **Zero PCB (Perfboard):** 1 board — *Already owned* (~₹15–₹25 value).
* **Solderless Breadboard:** 1 board — *Already owned* (~₹100 value).
* **Jumper Wires (M-M and M-F):** 1 set — *Already owned* (~₹80 value).
* **Tactile Push Button:** 1 unit — *Already owned* (~₹5 value).
* **Electrical Tape:** 1 roll — *Already owned* (~₹15–₹20 value; buy 1 extra roll if low for future projects).
* **CAT5/CAT6 Ethernet Cable ($1.5\text{ m}$–$2\text{ m}$):** 1 cable — *Ordered / incoming* (~₹40–₹70 value).
* **Flex Sensor ($2.2\text{ inch}$):** 1 unit — *Ordered / incoming* (~₹500–₹750 value).

### B. Remaining Parts to Buy Today in Pune (Cash Shopping List)
* **Mini-USB 5-Pin Data Cable ($1.5\text{ m}$–$2\text{ m}$):** 1 cable — **₹80 – ₹150** *(CRITICAL: Test fit on your Pro Micro at the shop and verify it is a DATA cable, not charging-only.)*
* **Tactile Push Buttons (2-pin or 4-pin, slightly taller stem preferred):** 3–4 units — **₹15 – ₹20 total** *(Used for right-click alongside your 1 flex sensor—or for both clicks if you choose the tactile-only reliability compromise.)*
* **Mini SPDT Slide Switch (3-pin, breadboard/PCB size):** 2 units (1 main + 1 spare) — **₹15 – ₹30 total** *(Physical pause switch on the hand.)*
* **Female Header Strip ($1 \times 40$ Berg Strip, $2.54\text{ mm}$ pitch):** 1 strip — **₹10 – ₹15** *(Cut into two 12-pin strips and solder onto the Zero PCB so your Pro Micro plugs in/out safely.)*
* **Velcro Straps & Elastic Finger Loops:** 1 set — **₹40 – ₹80** *(Mounts the MPU6050, pause switch, and finger sensors cleanly to your hand.)*
* **Small Plastic Zip Ties (4-inch / $100\text{ mm}$):** 1 small pack — **₹20 – ₹30** *(Mandatory strain relief inside the Hip Box and on the hand strap so arm movement doesn't tear solder joints.)*
* **Extra Electrical Tape (Optional for future builds):** 1 roll — **₹15 – ₹20**
* ***(Optional) Second $2.2\text{ inch}$ Flex Sensor:*** 1 unit — **₹500 – ₹750** *(Skip if tight on money/time—using 1 Flex Sensor for Left Click + 1 Tactile Button for Right Click, or 2 Tactile Buttons, works cleanly and reliably.)*

**Total Cash Needed Today (Without 2nd Flex Sensor):** **~₹195 – ₹345**

### C. Tools & Soldering Consumables Needed
* **Already Owned:** Digital Multimeter, Wire Strippers, Wire Cutters.
* **Needed for Soldering (Use MMIT College Lab or Buy):**
  * **60W Fine-Tip Soldering Iron:** ₹150 – ₹250 (or ₹0 at college lab).
  * **Thin Rosin-Core Solder Wire ($0.8\text{ mm}$):** ₹40 – ₹60.
  * **Soldering Flux Paste:** ₹25 – ₹40 *(Essential so solder flows cleanly without bridging Pro Micro pins).*
  * **Desoldering Pump (Solder Sucker):** ₹60 – ₹100 *(Lifesaver if you accidentally bridge two pins).*
  * **3D Printer Access:** ₹0 (MMIT IDEA Lab on Monday).
  * **Helping Hands:** *Skipped* — use your breadboard to hold headers straight and electrical tape + a heavy binder clip to hold the Zero PCB flat.

### D. Where to Buy Today in Pune
* **Do NOT drive to Robu.in (Dighi/Bhosari):** They are an online warehouse and do not do walk-in retail pickup.
* **Rajeev Electronics (Sadashiv Peth, near Shanipar / Sujata Mastani):** Best first stop for switches, female headers, buttons, soldering paste, and sensors.
* **Pioneer Electronics / MTS Electronics / AM Electronics (Budhwar Peth):** All within walking distance of each other for any leftover components.
* **Mini-USB Data Cable:** Any computer/mobile/camera cable shop right on Budhwar Peth or Sadashiv Peth road.

### E. Contingency Parts — $2.4\text{ GHz}$ Wireless Dongle (ONLY if Prof Rejects Wired — DO NOT BUY YET)
* **2x nRF24L01 $2.4\text{ GHz}$ Transceiver Modules:** ~₹120 – ₹180 each (₹240 – ₹360 total).
* **1x Extra Microcontroller (Arduino Nano / 2nd Pro Micro):** ~₹250 – ₹400 *(Needed because one MCU sits on your hip transmitting SPI packets, while your Pro Micro stays plugged into the laptop as the USB mouse dongle).*
* **1x $3.7\text{V}$ LiPo Battery + TP4056 Charging Module + $10\text{ }\mu\text{F}$ Capacitors:** ~₹200 – ₹300 *(Required to power the wearable once the USB cable is cut).*

---

## 5. Locked Hardware Pinout & 8-Wire CAT6 Color Map

> **CRITICAL WARNING:** Unlike an Arduino Uno (which uses `A4`/`A5`), the **Arduino Pro Micro uses `Pin 2` (SDA) and `Pin 3` (SCL)** for hardware I2C. Never wire buttons or switches to Pins 2 or 3.

### Locked Pro Micro Pinout & CAT6 Wire Assignment
Follow this exact color code (standard T568B Ethernet colors) when stripping both ends of your CAT5/CAT6 arm loom on Monday so you never mix up wires:

| CAT6 Wire Color | Hand Module End | Pro Micro Pin (Hip Box) | Signal / Purpose |
| :--- | :--- | :--- | :--- |
| **Orange** | MPU6050 `VCC` + Flex Sensor(s) Top Leg | `VCC` ($5\text{V}$) | Power supply to hand module |
| **White-Orange** | MPU6050 `GND` + Switch + Buttons Common | `GND` | Common ground rail |
| **Green** | MPU6050 `SDA` | **Pin `2`** | Hardware I2C Data |
| **White-Green** | MPU6050 `SCL` | **Pin `3`** | Hardware I2C Clock |
| **Blue** | Mini SPDT Slide Switch (Middle Pin) | **Pin `4`** | Physical Pause Switch (`INPUT_PULLUP`) |
| **White-Blue** | Index Flex Sensor Output *(or Left Tactile Button)* | **`A0`** *(or Pin `5`)* | Left Click *(add $10\text{ k}\Omega$ to `GND` inside Hip Box if flex)* |
| **Brown** | Right Tactile Button *(or 2nd Flex Sensor)* | **Pin `6`** *(or `A1`)* | Right Click (`INPUT_PULLUP` if button) |
| **White-Brown** | Extra Tactile Button *(Optional Window/Scroll Mode)* | **Pin `7`** | Dedicated Gesture / Resize / Scroll Modifier (`INPUT_PULLUP`) |

### Mandatory Safety Rules Before Plugging Into PC
1. **Multimeter Continuity Check First:** After soldering on Monday, set your multimeter to **Continuity (Beep) Mode** and touch `VCC` and `GND`. If it beeps, you have a dead short—**DO NOT plug into your laptop** until fixed!
2. **Anti-Hijack Code Lock:** Every Arduino sketch that calls `Mouse.move()` MUST include:
   * A `delay(5000);` at the top of `setup()` (gives you 5 seconds to hit Upload if something bugs out).
   * A check on `Pin 4` (`PAUSE_SWITCH_PIN`) so flipping the switch (or grounding Pin 4 with a jumper wire) immediately halts all mouse movement.

---

## 6. Solo Sprint Plan (Saturday $\rightarrow$ Wednesday 1:30 PM)

* **Saturday (Today — Parts & Bring-Up):**
  1. Buy the Mini-USB data cable and remaining ₹200–₹350 parts in Budhwar/Sadashiv Peth.
  2. Solder header pins onto the Pro Micro (using the breadboard to hold them straight) and MPU6050.
  3. Plug Pro Micro into PC $\rightarrow$ verify COM port in Arduino IDE 2.x (select **Arduino Leonardo** for $5\text{V}/16\text{ MHz}$ crystal) $\rightarrow$ confirm MPU6050 prints raw gyro/accel values on Serial Monitor.
* **Sunday (Full Working Breadboard Prototype):**
  1. Get smooth gyro cursor movement + deadzone + `Pin 4` pause switch + tactile left/right clicking working on the breadboard.
  2. Integrate incoming flex sensor (if delivered) with $10\text{ k}\Omega$ voltage divider and calibrate bend threshold.
  3. Add **Double-Flick Workflow Launcher** (`Ctrl + Shift + Alt + W` + AutoHotkey v2 script) and **Easy Window Resizing / Snapping**.
* **Monday (Permanent Assembly & 3D Print):**
  1. Solder female header strips, resistors, and the 8-core CAT6 arm loom onto the Zero PCB.
  2. Tape and Velcro the hand module onto the Velcro strap (insulate every solder joint with electrical tape + add zip-tie strain relief).
  3. Multimeter short-circuit test $\rightarrow$ plug in and verify full working hardware.
  4. Measure your finished Zero PCB + Pro Micro + Mini-USB plug with a ruler $\rightarrow$ have Claude generate the **OpenSCAD (`.scad`) Hip Box** with **Belt Loop Slots** $\rightarrow$ export `.stl` and 3D-print at MMIT IDEA Lab.
* **Tuesday (Buffer, Polish & Viva Insurance):**
  1. Assemble PCB into the 3D-printed Hip Box, secure CAT6 with internal zip tie, and stress-test real arm movement for 30 minutes.
  2. Add Air Scroll Mode (and Air Volume Control only if everything else is 100% solid).
  3. Record a crisp 60-second **backup demo video** on your phone (cursor, clicks, pause switch, double-flick launcher, window resize) in case a wire snaps right before viva.
  4. Finalize report & GitHub repo commits.
* **Wednesday (1:30 PM Final Submission):**
  * Pack electrical tape, spare jumper wire, laptop with Arduino IDE + AHK script ready, and your backup video.

---

## 7. Updated Master Prompt for Claude (Copy-Paste Ready)

Use **Claude Chat** today & tomorrow for breadboard wiring, photo checks, and step-by-step Arduino bring-up. Switch to **Claude Code** later only if organizing your GitHub repo or generating OpenSCAD files.

```text
You are my embedded systems, firmware, and OpenSCAD co-pilot for a solo college engineering project (SPPU Design Thinking & IDEA Lab). My hard final submission deadline is Wednesday at 1:30 PM. It is currently Saturday, and I want Tuesday as a buffer day.

### 1. Locked Architecture (Final Build — No Phase 2/3)
- **Device:** Wearable Gesture-Controlled Wired Air-Mouse (split-module design).
- **Hand Module (Velcro Strap + Electrical Tape — NO 3D-printed hand shell):** MPU6050 IMU + click inputs + physical SPDT pause switch.
- **Arm Loom:** 8-core CAT5/CAT6 Ethernet cable routing power & signals from hand to hip.
- **Hip Module (3D-Printed Box with Belt Loop Slots):** Zero PCB with soldered Female Header Strips + Arduino Pro Micro (ATmega32U4, 5V/16MHz, **Mini-USB port**) + 10k Ohm resistors.
- **PC Connection:** 1.5m–2m Mini-USB Data Cable directly to laptop (native plug-and-play USB HID mouse + keyboard; zero battery, zero lag).
- **Wireless Note:** Do NOT suggest ESP32, Bluetooth, or nRF24L01 wireless code unless I explicitly ask at the very end—this final build is wired.

### 2. Hardware Inventory
- **On hand / buying today:** Arduino Pro Micro (5V/16MHz, Mini-USB), MPU6050 breakout, 10k Ohm resistors, tactile push buttons, mini SPDT slide switch, female header strips, Zero PCB, breadboard, jumper wires, Mini-USB data cable, electrical tape, Velcro straps, zip ties, multimeter, 60W soldering iron kit.
- **Incoming:** CAT5/CAT6 cable, 1x 2.2-inch flex sensor (I will test with tactile buttons first, then add the flex sensor for left-click if it arrives on time, keeping tactile button for right-click).

### 3. Locked Pro Micro Pinout (DO NOT CHANGE)
Remember: Pro Micro hardware I2C is on Pins 2 & 3 (NOT A4/A5):
- `Pin 2` -> MPU6050 SDA
- `Pin 3` -> MPU6050 SCL
- `VCC` / `GND` -> MPU6050 VCC / GND
- `Pin 4` -> Physical SPDT Pause Switch (`INPUT_PULLUP` to GND; temporary jumper wire on breadboard)
- `Pin 5` -> Left Click tactile button (`INPUT_PULLUP` to GND) OR `A0` for Index Flex Sensor (+ 10k Ohm resistor to GND)
- `Pin 6` -> Right Click tactile button (`INPUT_PULLUP` to GND)
- `Pin 7` -> Optional Mode/Gesture tactile button (`INPUT_PULLUP` to GND)

### 4. Mandatory Firmware Safety & Library Rules
- **Anti-Hijack Lock:** EVERY sketch calling `Mouse.move()` MUST have `delay(5000)` in `setup()` AND immediately stop all mouse movement whenever `Pin 4` (Pause Switch) is `LOW`.
- **Libraries:** Start with standard `Wire.h`, `Mouse.h`, and `Keyboard.h` (plus `Adafruit_MPU6050` or clean raw I2C register reads). Do NOT switch to `HID-Project` until Step 5 (only if I decide to add Air Volume Control on Tuesday).

### 5. Step-by-Step Build Order (Wait for my confirmation after EACH step)
- **Step 1 (Bring-up):** Confirm Pro Micro Mini-USB COM port (board = Arduino Leonardo) + run I2C scanner + print raw MPU6050 gyro & accel axes to verify hand orientation.
- **Step 2 (Core Breadboard Demo):** Startup gyro bias calibration + deadzone jitter filter + smooth `Mouse.move()` + Pin 4 pause switch + tactile Left/Right click.
- **Step 3 (Flex Sensor — if arrived):** Swap Left Click to analog reading on `A0` with hysteresis threshold & debounce.
- **Step 4 (Signature Smart Features — Must Have):**
  1. **Double-Flick Workflow Launcher:** Accelerometer spike detector sends `Ctrl+Shift+Alt+W` to trigger a Windows AutoHotkey v2 script opening my workspace apps/tabs.
  2. **Easy Window Resizing / Snapping:** Gesture/combo to snap windows (`Win + Arrow` keys) AND/OR an AutoHotkey v2 hold-resize mode so I can smoothly resize windows in mid-air by tilting my wrist.
  3. **Air Scroll Mode:** Hold secondary button + wrist tilt to scroll smoothly via `Mouse.move(0, 0, wheel)`.
- **Step 5 (Monday CAD — OpenSCAD):** After I measure my soldered Zero PCB + Mini-USB plug, write clean OpenSCAD (`.scad`) code for a simple 2-piece Hip Box with:
  - 1x ~7mm round CAT6 entry hole with internal zip-tie anchor,
  - 1x rectangular Mini-USB cutout aligned to the Pro Micro,
  - **2x sturdy rectangular Belt Loop Slots** on the back wall (NO fragile spring clip).

Be concise, direct, and practical. Give exact wiring checks and expected Serial Monitor outputs for each test. Acknowledge briefly and give me **Step 1** right now.
```