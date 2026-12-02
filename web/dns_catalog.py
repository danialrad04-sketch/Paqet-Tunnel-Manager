"""DNS routing presets for HTTPS endpoints. Keys are stable across peer files."""


GROUPS = {
    "platforms": ("کنسول، لانچر و فروشگاه", {
        "playstation": ("PlayStation", ("playstation.com", "playstation.net", "playstationnetwork.com", "pscdn.co",
                                       "sonyentertainmentnetwork.com", "sonyinteractive.com")),
        "xbox": ("Xbox · Game Pass", ("xbox.com", "xboxlive.com", "xboxservices.com", "gamepass.com")),
        "nintendo": ("Nintendo · Switch", ("nintendo.com", "nintendo.net", "nintendo.co.jp", "nintendo.co.uk",
                                            "nintendo-europe.com", "nintendoaccount.com", "nintendoswitch.com")),
        "steam": ("Steam · CS2 · Dota 2", ("steampowered.com", "steamcommunity.com", "steamstatic.com",
                                             "steamcontent.com", "steamgames.com", "steamusercontent.com", "valvesoftware.com",
                                             "counter-strike.net", "dota2.com")),
        "gog": ("GOG · itch.io", ("gog.com", "itch.io")),
        "humble": ("Humble Bundle", ("humblebundle.com",)),
    }),
    "shooters": ("شوتر و رقابتی", {
        "epic": ("Epic · Fortnite · Rocket League", ("epicgames.com", "epicgames.dev", "epicgamescdn.com", "fortnite.com",
                                                    "rocketleague.com", "psyonix.com", "fallguys.com", "easyanticheat.net", "eac-cdn.com")),
        "battle": ("Battle.net · Call of Duty · Overwatch", ("battle.net", "blizzard.com", "blizzard.net", "callofduty.com",
                                                            "activision.com", "demonware.net", "overwatch.com", "worldofwarcraft.com",
                                                            "diablo4.com", "hearthstone.com")),
        "ea": ("EA · Apex · FC · Battlefield", ("ea.com", "easports.com", "eacdn.com", "apexlegends.com", "battlefield.com",
                                                 "eaaccess.com", "eaplay.com", "eamobile.com", "eaassets-a.akamaihd.net")),
        "riot": ("Riot · Valorant · LoL", ("riotgames.com", "valorant.com", "playvalorant.com", "leagueoflegends.com",
                                           "leagueoflegends.net", "riotcdn.com", "riotcdn.net", "pvp.net", "teamfighttactics.com")),
        "ubisoft": ("Ubisoft · Rainbow Six", ("ubisoft.com", "ubi.com", "ubisoftconnect.com", "ubisoftservices.com", "uplay.com",
                                                "rainbow6.com", "thedivision-game.com", "farcrygame.com")),
        "pubg": ("PUBG · PUBG Mobile", ("pubg.com", "pubgmobile.com", "krafton.com")),
        "faceit": ("FACEIT", ("faceit.com",)),
        "embark": ("THE FINALS · ARC Raiders", ("embark.games", "reachthefinals.com", "arcraiders.com")),
        "bungie": ("Bungie · Destiny", ("bungie.net", "bungie.com",)),
        "warframe": ("Warframe", ("warframe.com", "digitalextremes.com")),
        "wargaming": ("World of Tanks · Warships", ("wargaming.net", "worldoftanks.com", "worldofwarships.com")),
    }),
    "games": ("سایر بازی‌ها و موبایل", {
        "rockstar": ("Rockstar · GTA Online", ("rockstargames.com", "take2games.com", "gtaonline.com", "rsg.sc")),
        "bethesda": ("Bethesda", ("bethesda.net",)),
        "roblox": ("Roblox", ("roblox.com", "rbxcdn.com")),
        "minecraft": ("Minecraft", ("minecraft.net", "minecraftservices.com", "mojang.com")),
        "hoyo": ("HoYoverse · Genshin · Star Rail", ("hoyoverse.com", "mihoyo.com", "hoyolab.com")),
        "supercell": ("Supercell · Clash · Brawl Stars", ("supercell.com", "clashofclans.com", "clashroyale.com", "brawlstars.com")),
        "garena": ("Garena · Free Fire", ("garena.com", "garena.co.id", "garenanow.com")),
        "square": ("Square Enix · Final Fantasy XIV", ("square-enix.com", "finalfantasyxiv.com")),
        "poe": ("Path of Exile", ("pathofexile.com", "grindinggear.com")),
        "thatskygame": ("Sky · thatgamecompany", ("thatskygame.com", "thatgamecompany.com")),
        "netease": ("NetEase Games", ("neteasegames.com",)),
    }),
    "web": ("سایت‌ها و سرویس‌های دیگر", {
        "discord": ("Discord", ("discord.com", "discord.gg", "discordapp.com", "discordapp.net")),
        "twitch": ("Twitch", ("twitch.tv", "ttvnw.net")),
        "spotify": ("Spotify", ("spotify.com", "scdn.co")),
        "github": ("GitHub", ("github.com", "githubapp.com", "githubassets.com", "githubusercontent.com", "ghcr.io")),
        "gitlab": ("GitLab", ("gitlab.com", "gitlab-static.net")),
        "jetbrains": ("JetBrains", ("jetbrains.com",)),
        "docker": ("Docker · Quay", ("docker.com", "docker.io", "quay.io")),
        "packages": ("npm · PyPI · crates.io", ("npmjs.com", "npmjs.org", "pypi.org", "pythonhosted.org", "crates.io")),
        "ai": ("ChatGPT · Claude", ("chatgpt.com", "openai.com", "oaistatic.com", "oaiusercontent.com", "claude.ai", "anthropic.com")),
        "nvidia": ("NVIDIA", ("nvidia.com", "geforce.com")),
        "figma": ("Figma", ("figma.com",)),
    }),
}

SERVICES = {key: value for _, packages in GROUPS.values() for key, value in packages.items()}


def catalog():
    return [{"id": key, "label": label, "domains": list(domains), "group": group}
            for group, (_, packages) in GROUPS.items() for key, (label, domains) in packages.items()]
