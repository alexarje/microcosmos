# microcosmos

A performance environment for human micromotion.

One performer stands still. Armbands, a headband, a camera and a microphone listen to the movement that remains: muscle tension, sway, breath, pulse, attention. A set list of scenes turns that into sound, on stereo or on a small hemispherical speaker beside the performer. The sound rewards stillness rather than motion.

Microcosmos builds on fifteen years of research on standing still and micromotion at the University of Oslo, from the Sverm project and the Norwegian Championship of Standstill to the idea of inverse sonic microinteraction, where sound appears as the body comes to rest. The [Background](https://github.com/alexarje/microcosmos/wiki/Background) page tells that story.

## How it is put together

A Python hub reads the sensors, computes features and runs the set list. A SuperCollider engine renders the scenes. The two talk over OSC and can each be developed and tested on their own, with or without hardware.

## Documentation

Everything else is on the [wiki](https://github.com/alexarje/microcosmos/wiki):

- [Setup](https://github.com/alexarje/microcosmos/wiki/Setup) and [Running](https://github.com/alexarje/microcosmos/wiki/Running)
- [First Session](https://github.com/alexarje/microcosmos/wiki/First-Session), a checklist for the first time with the bands on
- [Design](https://github.com/alexarje/microcosmos/wiki/Design) and [Development](https://github.com/alexarje/microcosmos/wiki/Development)
- [Status](https://github.com/alexarje/microcosmos/wiki/Status), what works and what is still to come

## License

GNU General Public License v3. See [LICENSE](LICENSE).
