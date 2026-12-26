# spools.txt
<img width="1449" height="655" alt="image" src="https://github.com/user-attachments/assets/29898191-5afb-4bf0-a189-6ef09f7117ef" />
<br>
> [!WARNING]
> **DISCLAIMER:** THIS PROJECT IS STILL UNDER DEVELOPMENT. USE AT YOUR OWN RISK.

> [!NOTE]
> **INFO:** The filament brands are not associated with this project. This is my own little project to sort and track filament for 3D printing!

---

### 📂 Project Structure

| Directory | Files Included | Features & Notes |
| :--- | :--- | :--- |
| **`html-server/`** | `index.html`<br>`lang.js`<br>`ping.php` | • 🌍 Multilingual support<br>• 📡 Ping check on printer ports for online/offline status *(requires a webserver)*<br>• 🎨 Printer filament slot overview *(no automatic sync with printer)* |
| **`html/`** | `index.html` | • 🇬🇧 English only<br>• 🎨 Printer filament slot overview *(no automatic sync with printer)* |

Your Inventory stays locked until you unlock it. This prevents changes by missclicking.<br>
<img width="231" height="79" alt="image" src="https://github.com/user-attachments/assets/0d36df71-2d49-4db1-991f-2d3a9f74846b" /><br>
The Unlock/Lock Button is next to the Searchview.<br><br>

NEW: 
- Select your between Englisch, German and Spanish translation (spanish translation by translator, might be wrong)
- AMS filament layout
- Printer Online/Offline Check (currently under testing) Does need an selfhosted webserver to run the php and html file for checking anyother port than 80 or 443
- Edit Material, Brands and Tags in the options

Features:<br>
Add Filament:<br>
<img width="311" height="333" alt="image" src="https://github.com/user-attachments/assets/09946210-4ec9-4b18-9f23-07d81b0dfc41" /><br>
Add custom filament printing temperatures:<br>
<img width="114" height="109" alt="image" src="https://github.com/user-attachments/assets/9200592c-4319-4fdf-8beb-c0487402592b" /><br>
Add the filament color via Hex or RGB Code:<br>
<img width="314" height="162" alt="image" src="https://github.com/user-attachments/assets/1af65b25-3999-4df6-ae97-d3ed22921680" /><br>
Customize Options:<br>
<img width="307" height="425" alt="image" src="https://github.com/user-attachments/assets/11bb6653-8866-428e-a856-5a1551d6a50b" /><br>
Right-Click a row for more informations and settings.<br>

Locate your filament:<br>
In Storage, still in the box:<br>
<img width="162" height="42" alt="image" src="https://github.com/user-attachments/assets/684e0718-a904-4470-ab62-289ac52048d0" /><br>
Opened up, ready to use:<br>
<img width="143" height="47" alt="image" src="https://github.com/user-attachments/assets/6e711ac8-b431-4653-b7b1-fd2a175fb44f" /><br>
Loaded in your printer:<br>
<img width="148" height="49" alt="image" src="https://github.com/user-attachments/assets/d9e9ab22-5619-4153-a3b4-23a248f5863c" /><br>
Overview:<br>
<img width="135" height="68" alt="image" src="https://github.com/user-attachments/assets/541bb701-bcc5-46e6-8968-6ff70f6d4748" /><br>
<br><br>
<b>Customize for your needs</b><p></p>
Add or Remove Filament Brands:<br>
```const BRANDS = ["Bambu Lab","Prusament","Filament Unger",...];```<p></p>
Add or Remove Filament Material Types:<br>
```const MATS = ["PLA","PLA+","PLA Pure","PETG","ABS","ABS+","ASA","ASA CF","TPU","PA","PC"];```<p></p>
Add custom Tags:<br>
```const TAGS = [{id:'special', name:'SPECIAL', bg:'#fef3c7', fg:'#b45309'}, {id:'eol', name:'EOL', bg:'#fee2e2', fg:'#b91c1c'}];```<p></p>


