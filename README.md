# Funhaus

A walkable, real-time ray-traced octagonal room with mirrored walls, floor and ceiling. Each wall is modeled as 6 mm soda-lime glass over a silver backing: front-face Fresnel reflection, iron absorption along the slanted path through the glass, silver reflectance, and the internal bounces between them. Successive images dim and turn green, and a small flatness error warps the deep reflections.

A second room, **Mirror ball**, is a sphere lined on the inside with about a million small flat mirror tiles (1 cm at the default 6 m diameter), each angled toward the centre and glued slightly crooked. A smooth mirrored sphere would focus everything back toward its centre; the tiles' small tilts break that up into glitter. Tile size, tilt and gap are adjustable.

**Sound.** The TVs are the sound source: color bars play a 1 kHz test tone, the camera plays your mic, a video file plays its soundtrack. Room acoustics are computed live by tracing 3,000 sound rays from the TV stack through the same geometry, with per-band absorption for glass, wood and plaster, some diffuse scattering, and air absorption. The direct sound and early echoes (image sources up to second order in the octagon; floor plus curved-mirror specular points in the ball) are recomputed every frame and played through live delay lines with per-ear delay and level, so they follow you without lag. The ray-traced echogram supplies the reverb tail as a binaural impulse response in a convolver, rebuilt only when the room changes or you settle somewhere new. In the mirror ball the tiles are far smaller than sound wavelengths, so acoustically it is a smooth focusing shell.

**Screen room.** A third room whose walls are video walls, either stacks of the sculpted CRT sets (mixed styles, each showing the feed) or flat 16:9 panels with thin bezels. You become a mirror pillar of the same silvered glass; switch View to Orbit to see yourself reflecting the walls. Sound comes from the walls around you.

**VR.** The VR button starts a WebXR session in a headset browser (e.g. Quest Browser at linglab.org/funhaus): each eye is ray-traced with the headset's own projection and head pose; left stick walks, right stick snap-turns, and room-scale walking works. VR traces up to 20 mirror bounces at reduced resolution to hold frame rate.

The Sides control shows why an octagon's reflections tear at the corners. Only 3- and 4-sided rooms tile into a seamless kaleidoscope, because their corner angles divide 180°.

You move as a rolling AV cart stacked with six CRT televisions of different makes and eras (wood console, black 90s set, silver portable, beige computer monitor, white sphere set, red 70s portable), each facing a different way. Every screen shows the same source: color bars, your camera, a video file, or video feedback of your own view, and they repeat through every reflection (mirror-reversed in odd-numbered ones). The camera needs a normal web page (linglab.org); embedded viewers that block camera access can use a video file instead.

Live at https://linglab.org/funhaus/
