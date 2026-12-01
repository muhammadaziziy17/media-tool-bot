from . import audio, links, start, video

# Tartib muhim: aniqroq handlerlar oldin, umumiy matn handleri (links) oxirida.
routers = (start.router, video.router, audio.router, links.router)
