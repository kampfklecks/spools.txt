# spools.txt
<img width="1449" height="655" alt="image" src="https://github.com/user-attachments/assets/29898191-5afb-4bf0-a189-6ef09f7117ef" />
<br>

> [!WARNING]
> **DISCLAIMER:** THIS PROJECT IS STILL UNDER DEVELOPMENT. USE AT YOUR OWN RISK.

> [!NOTE]
> **INFO:** The filament brands are not associated with this project. This is my own little project to sort and track filament for 3D printing!

---

### Changelog

1. Estimated Filament Level for non RFID Spools <br> <img width="301" height="116" alt="image" src="https://github.com/user-attachments/assets/7879ccce-b4af-4109-98f4-1d9e81cb47bb" />

2. Saved Filament Level in your Inventory List <br><img width="44" height="110" alt="image" src="https://github.com/user-attachments/assets/71f402af-bd2e-4312-aba7-8a3422d7c9c3" />

3. Added Option to enable/disable MQTT Communication. Enabled by Default. Users can use the index.html now with disabled MQTT<br> <img width="343" height="30" alt="image" src="https://github.com/user-attachments/assets/9b68e8c2-edd0-4c78-9944-415acb6f7b94" />

4. Refresh MQTT Button for manual refresh.
5. The color name can now be added next to HEX-Code <br> <img width="198" height="48" alt="image" src="https://github.com/user-attachments/assets/51a7bd4f-b305-4444-95a8-a31bd56c6a0a" />


---

### 🚀 Quick Start & Setup

1. **Open the App:** Open `index.html` directly in any modern web browser (no installation required for offline tracking), or run it via your local Python/web server for live printer syncing.
2. **Unlock Editing:** By default, the interface starts in **Locked Mode (🔒)** to prevent accidental changes. Click the lock button in the top-right header to unlock editing.
3. **Automatic Saving:** All changes are automatically saved locally in your browser storage (and synced to disk if using the Python desktop app).

---

### ✨ Key Features & User Functions

#### 📦 Filament Inventory Management
* **Track Spools & Samples:** Add rolls by **Brand**, **Material**, **Color**, and **Spool Weight** (0.05 kg – 5.00 kg), or mark items as **Filament Samples**.
* **Storage vs. In Use:** Quickly move spools between **Storage (📦)** and **In Use (🪜)** with a single click, or adjust total quantities with `−` / `+` buttons.
* **Color Swatches & Print Temps:** Click any color box to assign a custom **Hex/RGB color** via a color picker, or click the material badge to log recommended **Nozzle & Bed temperatures (°C)**.
* **Right-Click Context Menu:** Right-click any filament row to edit details, return/empty a spool, apply status tags (e.g., `SILK`, `GLITTER`, `EOL`, `SPECIAL`, or custom tags), or delete the entry.
* **Live Stats & Filtering:** View real-time totals for active spools, empty colors, samples, and total weight (kg)—click any stat card to filter the table, or use the live search bar and column sorting.

#### 🖨️ Printfarm & AMS Slot Overview
* **Multi-Printer Setup:** Add printers with **4, 7, or 9 color slots** and expand 4-slot setups up to **4 AMS units (16 slots)**.
* **Manual Slot Tracking:** Assign filaments from your inventory to specific printer slots and track remaining levels (**100%**, **50%**, **25%**).
* **Live Bambu Lab MQTT Sync:** Enter a printer's **IP Address**, **Serial Number**, and **LAN Access Code** (when paired with the Python desktop backend) to automatically sync online/offline status, active AMS slots, nozzle/bed temperatures, print progress, and machine hours.

#### ⚙️ Customization, Backups & Diagnostics
* **Custom Lists:** Add, edit, or reset your own lists of **Brands**, **Materials**, and color-coded **Tags**.
* **Backup & Restore:** Export your entire vault and printer setup to a portable **`filament.txt`** file and re-import it anytime.
* **UI & Diagnostics:** Switch between **Light/Dark Mode**, adjust layout width (**Small / Medium / Large**), choose your language (**English, Deutsch, Español**), use the **Undo** button for accidental deletions, or inspect live traffic in the **MQTT Communication Log**.

---

### 🐍 Run the Python Code Yourself

1. Install **Python** and **pip**.
2. Install the required dependencies:
   ```powershell
   py -m pip install pywebview paho-mqtt
   ```
3. Start the application:
   ```powershell
   python .\main.py
   ```

---

### 📦 Compile the Executable Yourself

1. Install **Python** and **pip**.
2. Install the required dependencies:
   ```powershell
   py -m pip install pywebview paho-mqtt pyinstaller
   ```
3. Build the standalone `.exe`:
   ```powershell
   py -m pyinstaller --noconsole --onefile --add-data ".\index.html;." --add-data ".\lang.js;." .\main.py
   ```

---

### ⚡ Use Prebuilt Version from Releases

* **📦 All-in-One Executable:** A full version of **spools.txt** packaged into a single standalone file (`spools.exe`).
* **📡 Bambu Lab MQTT Support:** Live syncing for reading printer **temperatures**, **AMS slots**, and **print status**.


