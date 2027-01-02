# Bazaar Board (Ashita v4 add-on)

By UnNamedKiller. `/bb` opens and closes the window.

It lists every bazaar that is open in your world: players, bot players and the AFK shops, grouped by area with the nearest
first. Each item shows its price for one; point at it for its details. Click a seller to find them on the map: the mouse
wheel zooms, dragging moves it. Escape closes the window.

- It is off at first: switch it on in the launcher (OPTIONS > Addons) or with `/addon load bazaarboard`.
- It works in the world on your own PC. On The Hub, or as a visitor in someone else's world, it has no list to show.
- The list is made by the server's `modules/custom/late/bazaar_board.lua`, every 10 seconds and only while the window is open.
- The maps are your game's own pictures; none are shipped.

`xifo_escape.lua`, `port/maps.lua` and `port/map_data.lua` are wildthing's (GPL-3.0, see `LICENSE`), copied unchanged from
the other XI: Forever Offline add-ons. Change them there and copy them here (`dev/squad-tests/test_bazaarboard.lua` checks).
