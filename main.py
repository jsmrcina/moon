"""Entry point for pygbag (web build) and local runs."""
import asyncio
import pygame
import traceback


async def _boot():
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    # Yield once so the browser attaches to the SDL canvas before we draw.
    pygame.display.flip()
    await asyncio.sleep(0)
    try:
        from moon_phases import _main
        await _main()
    except Exception:
        font = pygame.font.Font(None, 22)
        screen.fill((40, 0, 0))
        y = 20
        for line in traceback.format_exc().splitlines():
            screen.blit(font.render(line[:120], True, (255, 200, 200)), (10, y))
            y += 22
        pygame.display.flip()
        while True:
            for _ in pygame.event.get():
                pass
            await asyncio.sleep(0.1)


asyncio.run(_boot())
