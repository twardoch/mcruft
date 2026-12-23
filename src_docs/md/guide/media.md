# Video and audio

These operations need `filmcraft-cli`, and `deckcraft-cli` to place media on slides.

```python
import mcruft

doc = mcruft.open("deck.pptx")

# Slides to video: five seconds each, or one duration per page.
doc.pages_to_keyframes("deck.mp4", seconds=5)

# Video stills to pages, at times in seconds.
clip = doc.add_media("intro.mp4")
stills = doc.keyframes_to_pages(clip, [0, 1.5, 3])

# Embed the clip on the first slide: x, y, width, height in points.
doc.pages[0].place_media(clip, (100, 80, 480, 270))
```

The video has no sound. Its frame size comes from the first page; pages with other proportions are
fitted onto white and reported as a `layout` loss. Times past the end of a video are refused.
`place_media` leaves the original deck untouched: the slide switches to an edited copy.
