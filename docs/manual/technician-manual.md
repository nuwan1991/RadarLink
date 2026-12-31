# RadarLink Technician Manual

Installation, set-up and troubleshooting

RadarLink version 2.2.4 · Manual issue 1 · 31 December 2026

RadarLink by Nuwan Bandara

> [!WARNING]
> RadarLink is a remote monitoring aid. It is **not for navigation**. The radar display is always the reference.

## 1. Overview

RadarLink copies the picture of a radar to a computer, shows it there, records it and sends it to viewers on the network. The radar itself is not changed: RadarLink only receives a copy of the picture.

![How the parts are connected](pictures/connection.svg "100%")

| Part | What it does |
|---|---|
| Video splitter | Copies the radar's monitor signal, so that the radar display keeps its own picture |
| Capture card | Turns the copied signal into a USB camera picture for the computer |
| Radar computer | Runs RadarLink: live picture, tracks, recording and the web page for viewers |
| Viewers | Watch in a normal web browser. Nothing has to be installed |
| Serial cable (optional) | Brings range, orientation and radar targets from the radar's data output |

### Who does what

| Person | Can do |
|---|---|
| **Viewer** | Watch the live picture, use playback and export clips |
| **Operator** | Also add tracks, marks and alerts, and set the range |
| **Administrator** (technician) | Also change every setting |

### The two screens

RadarLink opens in the **basic screen**, which operators use. **Administrator sign-in** on the left opens the **administrator screen** with all settings. It goes back to the basic screen after 10 minutes without use, or when you press **Sign out**.

![Basic screen, for operators](pictures/main_screen.png "78%")

![Administrator screen with the settings tabs](pictures/admin_screen.png "78%")

On some displays the buttons are above and below the radar instead of at the sides. Their names are the same.

## 2. Before you go to the site

### Equipment

| Item | Notes | ✓ |
|---|---|---|
| Radar computer | 64-bit Windows 10 or later. A Pentium Dual-Core E5400 with 4 GB of memory was used in a trial; a newer one is better | |
| Capture card | USB, UVC type (works as a camera without its own driver). USB 3.0 for high resolutions | |
| Video splitter | Same signal as the radar's monitor output (VGA, DVI or HDMI), with its power supply | |
| Video cables and adapters | Radar to splitter, splitter to display, splitter to capture card | |
| Network cable | Radar computer to the network switch | |
| USB to RS-422 adapter | Only if the radar's serial data is used. Isolated type is best | |
| UPS | For the radar computer, splitter and switch, if the power is not steady | |

### Files on a pen drive

| File | Use |
|---|---|
| `RadarLink-Setup-2.2.4.exe` | Installer. The best choice for a computer that runs day and night |
| `RadarLink-Offline-2.2.4.exe` | One file that runs without installing |
| `RadarLink-2.2.4-update.rlu` | Updates a RadarLink that is already installed |
| `RadarLink settings - <site>.txt` | Settings file, if the site was set up before |
| This manual | |

None of them needs the internet at the site.

### Information to get first

- Site name, and the latitude and longitude of the radar antenna in decimal degrees.
- A fixed IP address for the radar computer, with subnet mask and gateway, from the network administrator.
- The names and roles of the users.
- The type of the radar's monitor output, and its resolution. See the radar's own manual.

## 3. Connect the hardware

> [!WARNING]
> Get permission from the officer or operator in charge before you touch the radar's cables. The radar display goes dark while the splitter is put in. Follow the radar maker's safety instructions, and do not open the radar units.

1. Tell the operator that the radar display will be dark for a few minutes.
2. Disconnect the monitor cable from the radar's monitor output and connect it to the **input** of the splitter.
3. Connect **output 1** of the splitter to the radar display. Switch the splitter on.
4. Check that the radar display is as good as before. If not, take the splitter out again and use another type.
5. Connect **output 2** of the splitter to the capture card.
6. Connect the capture card directly to a USB port of the computer, not through a USB hub. Use a USB 3.0 port (often blue) if the card supports it.
7. Fix the cables so that nobody can pull them out, and label them.

### Serial data from the radar (optional)

The serial cable lets RadarLink follow the radar's range by itself and show the radar's own targets. The site also works without it: the operator then presses **Range** after each change of range.

1. Use an adapter that matches the radar output. Most radar data outputs are RS-422 (IEC 61162).
2. Connect only the **output** of the radar: TD-A and TD-B to RX+ and RX− of the adapter, and signal ground.
3. Do not connect anything to the radar's data input. RadarLink never sends on this port.

## 4. Install RadarLink

### Choose the version

| | Setup | Offline |
|---|---|---|
| Installing | About a minute | None, it runs directly |
| Start | Fast | A few seconds slower |
| Firewall | Can be set during the installation | Set it yourself |
| Updates | With an update file, and it can be undone | Replace the file |
| Use it for | A permanent site | A trial, or a computer where nothing may be installed |

### With the Setup file

![The installer](pictures/setup.png "60%")

1. Sign in to Windows with the account that will run RadarLink every day.
2. Double-click `RadarLink-Setup-2.2.4.exe`. If Windows shows *Windows protected your PC*, press **More info**, then **Run anyway**. Windows shows this because it does not know the publisher. Do this only with a file you received from the designer.
3. Read the licence and tick **I accept the licence terms**.
4. Keep the folder and the ticks as they are. Keep **Allow incoming connections in Windows Firewall** ticked, so that viewers can connect.
5. Press **Install**. When Windows asks for administrator permission, it is for the firewall. Press **Yes**.
6. RadarLink opens when it is finished.

<!-- page -->

### With the Offline file

1. Make a folder, for example `C:\RadarLink`, and copy `RadarLink-Offline-2.2.4.exe` into it.
2. Double-click the file. Press **More info** and **Run anyway** if Windows asks.
3. RadarLink makes the folder **RadarLink data** beside the file. It holds the settings, users, recordings and logs. If you move RadarLink, move both.
4. If Windows Firewall asks, tick **Private networks** and press **Allow access**. If it does not ask and viewers cannot connect, open *Command Prompt* as administrator and enter:

```
netsh advfirewall firewall add rule name="RadarLink 8080" dir=in action=allow protocol=TCP localport=8080
```

### Settings of Windows

1. *Settings → System → Power*: set **Sleep** to **Never**. The display may switch off; the computer must not sleep.
2. *Settings → Time and language*: set the right time zone and time. Tracks, recordings and the clock on the picture use it.
3. If the radar picture comes from a window or display of this computer (chapter 5), do not let Windows lock the screen.
4. Plan Windows updates for a time when a restart is acceptable.

## 5. Set up the site

At the first start RadarLink asks how to set up the site.

![The first start](pictures/first_start.png "46%")

### With a settings file

This is the quickest way for a repaired or replaced computer, or for a site like one you did before.

1. Press **Import settings…** and choose the settings file.
2. Enter the administrator password of the site where the file was made, and press **Next**.
3. Check the list. Choose **The same site** for a new or repaired computer. Choose **Another site** to keep the set-up but enter a new name and position.
4. Press **Import**. RadarLink shows what is still to do and starts again.

![Check the list before you press Import](pictures/import_settings.png "42%")

Then check the radar picture, the centre and edge of the radar, and the web address. The rest of this chapter shows where they are.

### By hand

Press **Set up by hand** and work through these steps in order.

> [!WARNING]
> A new RadarLink has no users. Until you add one, **anybody on the network can watch and change the settings**. Add the administrator first (chapter 6), before you connect the network cable or press Start.

### Step 1: the radar picture

![Capture tab, Add… : choose the device, test it, then mark the centre and the edge](pictures/add_picture.png "80%")

1. Open the **Capture** tab. Under *Radar pictures* press **Add…**
2. Enter a **Name**. Operators see this name on their button.
3. *Take from*: choose **Capture card**. *Device*: choose the capture card, often named *USB Video*. The camera of a laptop is also in this list.
4. Press **Test picture**. The radar must appear on the right.
5. Click the **centre** of the radar on the picture, then a point on its **edge**. A circle shows the result. Do it again if it is not exact, because bearings and distances depend on it.
6. Keep **Send only the round radar picture** ticked. It needs the least data.
7. Enter the **Range** the radar shows now, and the orientation: **N** north-up, **H** head-up, **C** course-up.
8. Enter the latitude and longitude of the antenna.
9. Press **Save**. In the list, select the new picture and press **Use**.
10. Press **▶ Start**. The sign must show **LIVE** in green.

If the picture is wrong in size or shape, set the **Resolution** on the Capture tab to the resolution of the radar's monitor output and press **Apply and restart**. With a USB 2.0 card and a high resolution, tick **MJPG mode**.

| Take from | Use it when | Remember |
|---|---|---|
| Capture card | The radar is connected with a video cable | The normal choice |
| One window | The radar is seen in a program, for example VNC | The window may be behind others, but not minimised or closed |
| Whole display | The radar fills one display of this computer | Everything on that display is sent, private messages too |
| Marked area | The radar is a part of a display | As above. It is black while Windows is locked |

### Step 2: the site and the overlay

![Overlay tab: range](pictures/tab_overlay_1.png "46%") ![Overlay tab: site](pictures/tab_overlay_4.png "46%")

1. Open the **Overlay** tab. Under *Site*, enter the **Site name** and check the position.
2. If the radar's serial data is connected, tick **Use the range and orientation sent by the radar (RSD)**. If not, enter the **Range (NM)**. The operator changes it later with the **Range** button.
3. Press **Apply targets and site**.
4. Compare with the radar: choose a clear fixed echo, press **+ Track** and click it. Its bearing and range must be the same as on the radar.
   - If all bearings are wrong by the same angle, enter that angle in **North correction (°)**.
   - If all distances are wrong by the same factor, check the range and the edge of the circle.

### Step 3: land and areas you do not want to show

![Overlay tab: areas to ignore](pictures/tab_overlay_3.png "46%")

1. Under *Areas to ignore* press **Draw area**. Click the corners round the land, and right-click to finish.
2. Echoes inside the area are not followed.
3. To hide an area from everybody, select it and press **Black out / show**. It is then black on every screen, in recordings and in OceanEye.

> [!WARNING]
> Echoes inside a blacked-out area cannot be brought back later, not even in recordings. Get approval from the person in charge of the site first.

### Step 4: the stream

![Stream tab](pictures/tab_stream.png "42%")

1. Open the **Stream** tab and press a preset. The change works at once.

| Preset | Frame rate | Use it for |
|---|---|---|
| Local network | 10 pictures per second | Viewers on the same network |
| Standard | 5 pictures per second | The normal choice |
| Satellite link | 1 picture per second, smaller | Slow or expensive connections |

2. Check the time zone. Sri Lanka is **5.5**. Press **Apply** beside it if you change it.

### Step 5: the serial data (if connected)

![Serial tab](pictures/tab_serial.png "40%")

1. Open the **Serial** tab and press **Search**. Choose the port of the adapter.
2. Choose the baud rate: usually **38400** (IEC 61162-2) or **4800** (IEC 61162-1). Check the radar's own settings.
3. Tick **Read radar serial data (NMEA)** and press **Apply serial settings**.
4. The text below the button shows whether data arrives.

Press **Save settings** on the left when all steps are done.

## 6. Users and security

![Network tab](pictures/tab_network.png "40%") ![Add user](pictures/add_user.png "36%")

### Add the users

1. Open the **Network** tab. **Require sign-in** must be ticked.
2. Press **Add user…** Enter a user name and a password twice, and choose the role **admin**. This is the administrator.
3. Add the operators and viewers the same way. Give each person an own user where possible, so that one can be removed without changing the others.
4. Keep **Basic screen for ordinary users** ticked.
5. Press **Sign out**, then **Administrator sign-in**, and check that your password works.

### Rules for a site in real use

| Setting | Set it to |
|---|---|
| Require sign-in | On |
| Use HTTPS (encrypted connection) | On. After a change press **Apply and restart** |
| Short passwords (trial) | **Off**. Passwords then need at least 8 characters. Change every short password set during the trial |
| End web sign-in after | 30 minutes without use and 12 hours are normal. A live picture that is open counts as use |
| Operators need a PIN | Optional. Each operator then chooses a PIN and needs it to go on duty |

- After 10 wrong passwords from one address within 5 minutes, that address must wait 5 minutes.
- **Security log** shows sign-ins, wrong passwords and changes of users and settings.
- Never write a password in this manual, on the computer or in the settings file name.

### The browser warning with HTTPS

RadarLink makes its own certificate. The browser does not know it and says *Your connection is not private* at the first visit. On the viewer's computer:

1. Check that the address is the one of the radar computer.
2. To be sure, open the certificate in the browser and compare its SHA-256 fingerprint with the one on the **Network** tab (**Copy fingerprint**).
3. Choose **Advanced**, then **Continue**.

If the warning comes back later without a reason, do not continue. Find out why first.

## 7. Network and viewers

### Give the computer a fixed address

If the address changes, the viewers' links stop working. Use one of these ways:

- Ask the network administrator to reserve the address for this computer in the router (DHCP reservation), or
- *Settings → Network and Internet → Ethernet → IP assignment → Edit → Manual*, and enter the address, subnet mask and gateway you were given.

Set the network to **Private** in the same window.

### Find the web address

Press **Web address…** on the left of the window. It shows the address in large letters, with a code for a phone camera. It looks like this:

```
https://192.168.10.20:8080
```

`https` changes to `http` when HTTPS is off. `192.168.10.20` is an example: use the address of your own site.

If the address of the computer changes, RadarLink shows the new one within about 15 seconds and tells the administrator. With HTTPS on, press **New certificate** on the Network tab, then **Apply and restart**.

### Test from another computer

1. On another computer in the same network, open the web address in the browser.
2. Sign in with the **viewer** user, not as administrator.
3. Check the live picture, then **Playback**, then **Sign out**.

![Sign-in page. The warning is shown only when HTTPS is off](pictures/web_sign_in.png "44%")

![The live page in the browser](pictures/web_live.png "70%")

### Viewers in another place

> [!WARNING]
> Do not open the port of RadarLink to the internet in the router. Use a VPN or the RadarLink Relay.

| Way | Use it when |
|---|---|
| Internal network | The viewer's network is connected to the site's network |
| VPN, for example Tailscale | The site is on Starlink or mobile data, which block connections from outside |
| RadarLink Relay | An operations room watches several sites. The site connects **out** to the relay |

For the relay, open the **System** tab, *Connection to the operations room*. Tick **Connect out to a RadarLink Relay**, enter the relay address, port and site key you got from the operations room, and press **Apply and restart**. The text below must say *Connected*.

![System tab: connection to the operations room](pictures/tab_system_2.png "44%")

For slow or expensive links, set **Best picture quality** and a **Monthly data limit** under *Remote connections* on the System tab.

## 8. Recording and automatic start

### Recording

![Recording tab](pictures/tab_recording.png "42%")

1. Open the **Recording** tab. **Record the radar picture** must be ticked.
2. Choose how often a picture is kept: from every 10 seconds to every 30 minutes.
3. Set the **Storage limit** in GB. When it is reached, the oldest pictures are deleted first. The text below shows how many days fit.
4. Press **Apply**.
5. For another drive, choose the **Folder**, then press **Apply and restart**.

**Encrypt new recordings** protects the pictures if somebody takes the disk. RadarLink shows a recovery key **once**. Write it down and give it to the person in charge: without it, the recordings cannot be opened on another computer.

Everybody who can sign in can see the recordings on the **Playback** page.

![The Playback page](pictures/web_playback.png "66%")

### Start again after a power cut

![System tab: settings file and automatic start](pictures/tab_system_1.png "42%")

1. On the **System** tab press **Run RadarLink when Windows starts**. This also ticks **Start streaming automatically when RadarLink opens**.
2. In the computer's BIOS, set the computer to switch on when the power comes back. The setting is often called *Restore on AC power loss*.
3. RadarLink starts only after somebody signs in to Windows. If the computer must start without anybody, ask the person in charge whether Windows may sign in by itself. Allow this only where the room is locked.
4. Test it: restart the computer and wait. The sign must show **LIVE** without pressing anything.

## 9. Test and hand over

Do every test with the operator beside you. Write the result down.

| No. | Test | Result | ✓ |
|---|---|---|---|
| 1 | The radar display is as good as before the installation | | |
| 2 | RadarLink shows **LIVE** and the picture is the same as on the radar | | |
| 3 | The bearing and range of one fixed echo are the same as on the radar | | |
| 4 | Change the range on the radar and in RadarLink: the echo is still right | | |
| 5 | Disconnect the video from the capture card: **NO SIGNAL** or **NOT CHANGING** is shown (this can take a minute or two). Connect it again: **LIVE** comes back by itself | | |
| 6 | A viewer signs in on another computer and sees the live picture | | |
| 7 | **Playback** shows pictures of today | | |
| 8 | Restart the computer: RadarLink starts and shows **LIVE** by itself | | |
| 9 | The basic screen is shown, and the settings need the administrator password | | |
| 10 | Short passwords (trial) is off, and the trial passwords are changed | | |
| 11 | The settings are exported and kept in a safe place | | |

Before you leave:

1. Teach the operator the steps of the Operator SOP and leave a printed copy.
2. Give the viewers their address, user name and password, each person separately.
3. Fill in the site record sheet (Annex A).

| | Name and rank | Signature | Date |
|---|---|---|---|
| Technician | | | |
| Person in charge of the site | | | |

## 10. Care and updates

### Regular checks

| When | Check |
|---|---|
| Every day (operator) | The sign shows **LIVE**, and the time on the picture is right |
| Every month | Cables and splitter. Free space on the disk. Days of recording on the Recording tab. The security log for wrong passwords |
| After each change of settings | Export the settings again |
| Every six months | Restart test (chapter 9, test 8). Remove users who have left |

### Keep a copy of the settings

1. **System** tab, **Export settings…** Save the file on a pen drive.
2. Keep the pen drive in a safe place. The file is **not encrypted**. It holds the site, the users and the contact details.

These are not in the file, and must be entered again on a new computer: the relay site key, the control password, the recording keys and the handover keys.

### Update

1. Export the settings.
2. With the **Setup** version: **System** tab, **Install update from file…**, and choose the `.rlu` file. Streaming goes on during the installation. RadarLink then asks to restart, which stops the picture for a few seconds.
3. With the **Offline** version: close RadarLink, and put the new file in the place of the old one, beside the folder **RadarLink data**. Start the new file.
4. Do tests 2, 6 and 7 of chapter 9.

RadarLink refuses an update file that is damaged, not from the designer, or older than the installed version.

**Undo last update** on the System tab brings the version before it back. Settings and recordings stay.

### Move to a new computer

1. Export the settings on the old computer, if it still works.
2. Install RadarLink on the new computer (chapter 4) and import the file as **The same site** (chapter 5).
3. Give the new computer the same IP address. The old one must be off the network.
4. For old recordings, copy the folder of the recordings. If they are encrypted, enter the recovery key on the Recording tab.
5. Do all tests of chapter 9.

### Remove RadarLink

Windows *Settings → Apps → RadarLink → Uninstall*. Settings, users and recordings stay in the folder. When the person in charge agrees, delete them before the computer leaves the site.

## 11. Troubleshooting

Start with the sign at the top of the window and find the table below. Change **one thing at a time** and look at the sign again. If nothing helps, collect the information at the end of this chapter.

### The picture

| What you see | Likely cause | What to do |
|---|---|---|
| **NO SIGNAL** | No video, wrong device, or the USB cable was moved | 1. Check that the radar display works. 2. Check the splitter's power and both cables. 3. Disconnect and connect the USB cable of the capture card. 4. Capture tab: **Change…**, choose the device again, **Test picture** |
| **NOT CHANGING** | The radar or a cable stopped, or the VNC connection stands still | Look at the radar. Check the cables. For VNC, connect it again. If the radar is really in standby, this is normal |
| **STOPPED** | Streaming is not started | Press **▶ Start** |
| **Capture device not found** at the start | The card is not connected, or another program uses it | Close other camera programs (Teams, Zoom, OBS). Try another USB port |
| The camera of the laptop is shown | Wrong device | Capture tab: **Change…**, choose *USB Video* |
| Black picture, with **LIVE** or **NOT CHANGING** | The splitter gives no signal to the card, or copy protection (HDCP) | Connect a normal monitor to splitter output 2. If it is black too, the splitter or cable is the cause |
| Picture cut off, blurred or shifted | Resolution does not match | Capture tab: set the resolution of the radar output, **Apply and restart**, then mark the centre and edge again |
| Picture is slow or stops and goes | USB 2.0 card at a high resolution, or a weak computer | Tick **MJPG mode**. Use a USB 3.0 port. Stream tab: lower the frame rate |
| Wrong colours, or two pictures over each other | Bad cable or adapter | Replace the cable between splitter and card |
| *The window … is minimised* or *is not open* | The program with the radar is closed or minimised | Open it. It may be behind other windows |
| Black while nobody is at the computer | Windows locked the screen, with *Whole display* or *Marked area* | Turn off the lock, or use *One window* or a capture card |

### The network and the web page

| What you see | Likely cause | What to do |
|---|---|---|
| The page opens on the radar computer, but not on others | Firewall, or the network is set to *Public* | Set the network to *Private*. Run the Setup again with the firewall ticked, or use the command in chapter 4. *Listen address* on the Network tab must be `0.0.0.0` |
| The page opens nowhere | RadarLink is stopped, or the address or port is wrong | Press **▶ Start**. Compare the address with **Web address…**, also `http` or `https` |
| It worked yesterday, not today | The IP address changed | Look at **Web address…** Give the computer a fixed address (chapter 7) |
| *The web server cannot start on port 8080* | Another program or a second RadarLink uses the port | Close the second RadarLink. If it is another program, choose another port on the Network tab, for example 8081, then **Apply and restart**, and allow that port in the firewall |
| *Your connection is not private* | RadarLink's own certificate | Normal at the first visit (chapter 6) |
| *The certificate does not list …* on the Network tab | The IP address changed | **New certificate**, then **Apply and restart** |
| Slow or late picture at one viewer | Weak connection of that viewer | On the web page choose **Medium** or **Low** |
| Slow at all viewers | Network of the site | Stream tab: *Satellite link* preset, and *Radar circle* on the Capture tab |
| The relay says it is not connected | Address, port or key, or the relay's certificate changed | Check the three values with the operations room. Press **Forget** only if they changed the certificate on purpose |

To test the connection from the viewer's computer, open *PowerShell* and enter this, with the address of the radar computer:

```
Test-NetConnection 192.168.10.20 -Port 8080
```

`TcpTestSucceeded : True` means that the network and the firewall are right.

### Sign-in

| What you see | Likely cause | What to do |
|---|---|---|
| Wrong user name or password | Typing, Caps Lock, or the password was changed | Network tab: select the user, **Password…**, and set a new one |
| Too many wrong passwords | 10 wrong tries from this address | Wait 5 minutes |
| Asked to sign in again | The time limit was reached | Normal. The administrator can change it (chapter 6) |
| *This account is not an administrator* | Viewer or operator account | Use the administrator account |
| A user cannot change anything | Role *viewer* | Network tab: **Role…** |
| Administrator password lost | | Another administrator can set a new one. If there is none, close RadarLink, rename `radarlink_config.json` in its folder and start again. RadarLink is then new and must be set up again (chapter 5) |

### Tracks, range and recording

| What you see | Likely cause | What to do |
|---|---|---|
| Bearings wrong by the same angle | Orientation or north | Check N, H or C. Set the **North correction** (chapter 5, step 2) |
| Distances wrong | The range in RadarLink is not the range of the radar | Press **Range** and choose the right one |
| Bearings and distances wrong in different ways | Centre or edge marked wrongly | Capture tab: **Change…**, mark them again |
| Tracks are lost very often | Weak echoes, rain, or sea clutter | Adjust the radar first. Then lower *Minimum echo brightness* on the Overlay tab a little, and **Apply tracking** |
| Tracks jump to the land | Land is not marked | Draw an area to ignore over it |
| No serial data | Port, baud rate, or the two data wires changed over | Press **Search** and choose the port. Try 4800 and 38400. Change over A and B |
| Alerts give no sound | Alerts are off at each start | Press **Alerts off** once. To have them on at the start: Overlay tab, *Alerts at the start* |
| No recordings of today | Recording is off, or the disk is full or missing | Recording tab: read the text below the buttons. Check the disk and the folder |
| Old recordings are gone | The storage limit was reached | Normal. Raise the limit, or keep fewer pictures |
| Encrypted recordings do not open | They were made on another computer | Recording tab: **Enter a recovery key…** |

### The program

| What you see | Likely cause | What to do |
|---|---|---|
| *Windows protected your PC* | The publisher is not known to Windows | **More info → Run anyway**, only for a file from the designer |
| *RadarLink cannot start on this PC* | Damaged copy, 32-bit Windows, or a very old processor | Copy or install it again. Read the details in the message |
| Antivirus removes the file | False alarm | Compare the SHA-256 checksum with the one on the release page. If it is the same, allow the file. If not, delete it |
| *Program files* warning at the start | A program file was changed or damaged | Run the Setup file again. Settings stay. If it comes back, tell the designer |
| RadarLink does not start with Windows | Not set, or nobody signed in to Windows | Chapter 8 |
| *Enter again (settings came from another PC)* | Keys are protected for one computer only | Enter the keys named in the message |
| Problems after an import | Wrong settings file | System tab: **Go back to previous settings** |
| Problems after an update | | System tab: **Undo last update** |

To see the checksum of a file, open *PowerShell* in its folder and enter:

```
Get-FileHash .\RadarLink-Setup-2.2.4.exe
```

### When you need help from the designer

Collect this before you call:

- The version (press **About**) and whether it is the Setup or the Offline version.
- What the sign shows, and a photo of the whole screen with the message.
- What was changed last, and when the problem started.
- What you already tried from the tables above.

Do not send passwords, the settings file or radar pictures over a public service without approval.

## Annex A. Site record sheet

Fill this in and keep it at the site in a safe place. **Do not write passwords here.**

| | |
|---|---|
| Site name | |
| Antenna position (latitude, longitude) | |
| Radar type and monitor output | |
| Radar resolution | |
| Splitter (make and model) | |
| Capture card (make and model) | |
| Computer (make, model, serial number) | |
| Windows version and account | |
| RadarLink version (Setup or Offline) | |
| Folder of RadarLink | |
| IP address, subnet mask, gateway | |
| Web address and port | |
| Radar centre X, Y and radius | |
| North correction | |
| Serial port and baud rate | |
| Recording: every … , limit … GB, folder | |
| Relay address and site port | |
| Where the settings file is kept | |
| Who keeps the administrator password | |
| Who keeps the recovery key of the recordings | |
| Installed by, date | |

### Changes and repairs

| Date | What was done | Name |
|---|---|---|
| | | |
| | | |
| | | |
| | | |
| | | |

## Annex B. The settings tabs

| Tab | What is set there |
|---|---|
| Capture | Radar pictures, capture device, resolution, the area sent to viewers, warning when the picture stops changing |
| Stream | Frame rate, picture quality and size, time zone, presets, high-clarity picture, virtual camera |
| Recording | Interval, storage limit, folder, encryption |
| Network | Port, users, sign-in times, PIN, HTTPS, web addresses, basic screen |
| System | Settings file, automatic start, relay, remote connections, handover between sites, updates |
| Serial | Data from the radar |
| Overlay | Range, orientation, collision warning, tracking, alerts at the start, areas to ignore, site name and position |
| AI | Suggestions of an optional AI. Off until an administrator approves one |
| OceanEye | Connection to OceanEye: site ID and access keys |
| Control | Remote control of the radar keyboard. Do not use it without orders from the person in charge |
| About | Version, designer and help |

### Files in the RadarLink folder

| File or folder | What it holds |
|---|---|
| `radarlink_config.json` | All settings and users. Do not edit it by hand |
| `recordings` | The recorded pictures, unless another folder is set |
| `certs` | The HTTPS certificate |
| `security_log.csv` | Sign-ins, wrong passwords, changes |
| `operator_log.csv` | Operators on duty |
| `track_history.csv` | Tracks, marks and alerts. Opens in Excel |

With the Offline version these are in the folder **RadarLink data**.

### Ports

| Port | Use | Open it in the firewall |
|---|---|---|
| 8080 TCP | Web page for viewers | Yes |
| 10110 TCP | Radar data for chart programs, for example OpenCPN | Only if it is used |
| 8700 TCP | RadarLink Relay | Only on the operations room computer |

### Changes of this manual

| Issue | Date | RadarLink | What changed |
|---|---|---|---|
| 1 | 31 December 2026 | 2.2.4 | First issue |
