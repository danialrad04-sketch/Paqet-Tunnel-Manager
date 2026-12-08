"""DNS routing presets for HTTPS endpoints. Keys are stable across peer files."""

import re
from functools import lru_cache

HOSTNAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


GROUPS = {
    "platforms": ("کنسول، لانچر و فروشگاه", {
        "playstation": ("PlayStation", ("playstation.com", "playstation.net", "playstationnetwork.com", "pscdn.co",
                                       "sonyentertainmentnetwork.com", "sonyinteractive.com")),
        "xbox": ("Xbox · Game Pass", ("xbox.com", "xboxlive.com", "xboxservices.com", "gamepass.com")),
        "nintendo": ("Nintendo · Switch", ("nintendo.com", "nintendo.net", "nintendo.co.jp", "nintendo.co.uk",
                                            "nintendo-europe.com", "nintendoaccount.com", "nintendoswitch.com")),
        "steam": ("Steam · CS2 · Dota 2", ("store.steampowered.com", "help.steampowered.com", "steamcommunity.com",
                                             "api.steampowered.com", "login.steampowered.com", "checkout.steampowered.com",
                                             "cdn.steampowered.com")),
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
    "online": ("بازی‌های آنلاین و سرویس‌های ناشر", {
        "cod-mobile": ("Call of Duty Mobile · CODM · کالاف موبایل", ("www.callofduty.com", "profile.callofduty.com", "support.activision.com")),
        "mobile-legends": ("Mobile Legends · Bang Bang · موبایل لجندز", ("www.mobilelegends.com",)),
        "blood-strike": ("Blood Strike · بلاد استرایک", ("www.blood-strike.com",)),
        "delta-force": ("Delta Force · دلتا فورس", ("www.playdeltaforce.com", "account.levelinfinite.com")),
        "arena-breakout": ("Arena Breakout · Infinite", ("www.arenabreakout.com", "www.arenabreakoutinfinite.com", "account.levelinfinite.com")),
        "wuthering-waves": ("Wuthering Waves · Kuro Games", ("wutheringwaves.kurogames.com",)),
        "marvel-rivals": ("Marvel Rivals · مارول رایولز", ("www.marvelrivals.com",)),
        "helldivers": ("Helldivers 2 · Arrowhead", ("www.arrowheadgamestudios.com",)),
        "tarkov": ("Escape from Tarkov · Arena", ("www.escapefromtarkov.com", "arena.tarkov.com")),
        "dayz": ("DayZ · Arma · Bohemia", ("dayz.com", "www.bohemia.net", "account.bistudio.com")),
        "rust": ("Rust · Facepunch", ("rust.facepunch.com",)),
        "dead-by-daylight": ("Dead by Daylight · Behaviour", ("deadbydaylight.com", "account.bhvr.com")),
        "sea-of-thieves": ("Sea of Thieves · Rare", ("www.seaofthieves.com",)),
        "forza": ("Forza Horizon · Motorsport", ("forza.net",)),
        "nba2k": ("NBA 2K · WWE 2K", ("nba.2k.com", "wwe.2k.com", "accounts.2k.com")),
        "efootball": ("eFootball · Konami · ای‌فوتبال", ("www.konami.com", "my.konami.net", "my1.konami.net", "efootball-point.konami.net")),
        "genshin-platform": ("Zenless Zone Zero · HoYoPlay", ("zenless.hoyoverse.com", "hoyoplay.hoyoverse.com", "account.hoyoverse.com")),
        "roblox-studio": ("Roblox Studio · Creator Hub", ("create.roblox.com", "apis.roblox.com")),
        "runescape": ("RuneScape · Old School · Jagex", ("www.runescape.com", "oldschool.runescape.com", "account.jagex.com")),
        "guild-wars": ("Guild Wars 2 · ArenaNet", ("www.guildwars2.com", "account.arena.net")),
        "elder-scrolls-online": ("The Elder Scrolls Online · ESO", ("www.elderscrollsonline.com", "account.elderscrollsonline.com")),
        "black-desert": ("Black Desert · Pearl Abyss", ("www.naeu.playblackdesert.com", "account.pearlabyss.com")),
        "albion": ("Albion Online · Sandbox Interactive", ("albiononline.com",)),
        "lost-ark": ("Lost Ark · Amazon Games", ("www.playlostark.com", "www.amazongames.com")),
        "eve": ("EVE Online · CCP", ("www.eveonline.com", "login.eveonline.com")),
        "crossout": ("Crossout · War Thunder · Gaijin", ("crossout.net", "warthunder.com", "login.gaijin.net")),
        "palworld": ("Palworld · Pocketpair", ("www.pocketpair.jp",)),
        "star-citizen": ("Star Citizen · Roberts Space Industries", ("robertsspaceindustries.com",)),
        "stumble-guys": ("Stumble Guys · Scopely", ("www.stumbleguys.com",)),
        "pokemon": ("Pokémon GO · Pokémon UNITE", ("pokemongolive.com", "unite.pokemon.com", "club.pokemon.com")),
        "geometry-dash": ("Geometry Dash · RobTop", ("www.robtopgames.com",)),
    }),
    "publishers": ("بسته‌های تکمیلی بازی", {
        "squad": ("Offworld · Squad · Starship Troopers", ("www.joinsquad.com", "www.offworldindustries.com")),
        "hunt": ("Crytek · Hunt: Showdown", ("www.huntshowdown.com", "www.crytek.com")),
        "ready-or-not": ("VOID Interactive · Ready or Not", ("voidinteractive.net",)),
        "heroes": ("NetEase · Naraka · FragPunk", ("www.narakathegame.com", "www.fragpunk.com")),
        "throne": ("NCSOFT · THRONE AND LIBERTY", ("www.playthroneandliberty.com",)),
        "warhammer": ("Focus · Warhammer", ("www.focus-entmt.com", "www.warhammer-community.com")),
        "fighting": ("Capcom · Bandai Namco · Mortal Kombat", ("www.streetfighter.com", "www.bandainamcoent.com", "www.mortalkombat.com")),
        "racing": ("iRacing · Assetto Corsa · Trackmania", ("www.iracing.com", "assettocorsa.gg", "www.trackmania.com")),
        "splitgate": ("1047 Games · Splitgate", ("www.splitgate.com", "support.splitgate.com")),
        "honor-of-kings": ("Level Infinite · Honor of Kings", ("www.honorofkings.com", "account.levelinfinite.com")),
        "borderlands": ("2K · Borderlands", ("borderlands.2k.com", "accounts.2k.com")),
        "marathon": ("Bungie · Marathon", ("www.playmarathon.com", "help.bungie.net")),
        "party": ("Among Us · Palia", ("www.innersloth.com", "palia.com")),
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


EXACT_SERVICES = frozenset(GROUPS["online"][1]) | frozenset(GROUPS["publishers"][1]) | {"steam"}
SUPPORT = {
    "efootball": "https://www.konami.com/efootball/en/page/online_match",
    "squad": "https://www.joinsquad.com/",
    "hunt": "https://www.huntshowdown.com/",
    "splitgate": "https://support.splitgate.com/hc/en-us/articles/32048091883031-SPLITGATE-Arena-Reloaded-FAQ",
    "marathon": "https://help.bungie.net/",
    "steam": "https://help.steampowered.com/en/faqs/view/2EA8-4D75-DA21-31EB",
    "riot": "https://support.riotgames.com/en-us/valorant/support-tools/how-to-set-up-port-forwarding/",
    "battle": "https://support.activision.com/articles/ports-used-for-call-of-duty-games/",
    "epic": "https://www.epicgames.com/help/c-37599050/c-42869540/que-puertos-requiere-rocket-league-a11689647",
}


# Stable IDs for profile records. Platform codes are P=PC, C=console, M=mobile.
# DNS bundles describe publisher web/account coverage. They are never used as match IP ranges.
GAME_GROUPS = {
    "shooter": "شوتر و بتل رویال",
    "sports": "ورزشی، مسابقه‌ای و مبارزه‌ای",
    "rpg": "نقش‌آفرینی و جهان آنلاین",
    "coop": "بقا، همکاری و سندباکس",
    "strategy": "استراتژی و MOBA",
    "casual": "موبایل و گروهی",
}
GAME_ROWS = {
    "shooter": (
        ("cs2", "Counter-Strike 2", "P", "steam faceit", "CS2 CSGO کانتر کانتر استرایک"),
        ("valorant", "VALORANT", "PC", "riot", "ولورانت ولورنت"),
        ("fortnite", "Fortnite", "PCM", "epic", "فورتنایت فورت نایت"),
        ("pubg-pc", "PUBG: Battlegrounds", "PC", "pubg", "پابجی پی سی"),
        ("pubg-mobile", "PUBG Mobile", "M", "pubg", "پابجی موبایل"),
        ("bgmi", "Battlegrounds Mobile India", "M", "pubg", "BGMI"),
        ("cod-warzone", "Call of Duty: Warzone", "PC", "battle", "کالاف وارزون کال آو دیوتی"),
        ("cod-black-ops", "Call of Duty: Black Ops", "PC", "battle", "بلک اپس BO6 BO7"),
        ("cod-modern-warfare", "Call of Duty: Modern Warfare", "PC", "battle", "MW2 MW3 مدرن وارفر"),
        ("codm", "Call of Duty: Mobile", "M", "cod-mobile", "CODM کالاف موبایل"),
        ("apex-legends", "Apex Legends", "PC", "ea", "اپکس ایپکس"),
        ("battlefield-6", "Battlefield 6", "PC", "ea", "BF6 بتلفیلد بتل فیلد"),
        ("battlefield-redsec", "Battlefield REDSEC", "PC", "ea", "ردسک بتلفیلد"),
        ("battlefield-2042", "Battlefield 2042", "PC", "ea", "BF2042 بتلفیلد"),
        ("battlefield-v", "Battlefield V", "PC", "ea", "BFV بتلفیلد"),
        ("battlefield-1", "Battlefield 1", "PC", "ea", "BF1 بتلفیلد"),
        ("overwatch-2", "Overwatch 2", "PC", "battle", "اورواچ OW2"),
        ("rainbow-six", "Rainbow Six Siege X", "PC", "ubisoft", "R6 رینبو سیکس سیج"),
        ("the-finals", "THE FINALS", "PC", "embark", "فاینالز د فاینالز"),
        ("arc-raiders", "ARC Raiders", "PC", "embark", "آرک ریدرز"),
        ("marvel-rivals", "Marvel Rivals", "PC", "marvel-rivals", "مارول رایولز"),
        ("tarkov", "Escape from Tarkov", "P", "tarkov", "EFT تارکوف"),
        ("tarkov-arena", "Escape from Tarkov: Arena", "P", "tarkov", "تارکوف آرنا"),
        ("squad", "Squad", "P", "squad steam", "اسکواد"),
        ("squad-44", "Squad 44", "P", "steam squad", "Post Scriptum"),
        ("hell-let-loose", "Hell Let Loose", "PC", "steam", "HLL"),
        ("hunt", "Hunt: Showdown 1896", "PC", "hunt", "هانت شودان"),
        ("ready-or-not", "Ready or Not", "PC", "ready-or-not steam", "RON"),
        ("insurgency", "Insurgency: Sandstorm", "PC", "steam", "اینسارجنسی"),
        ("arma-3", "Arma 3", "P", "dayz steam", "آرما"),
        ("arma-reforger", "Arma Reforger", "PC", "dayz", "آرما ریفورجر"),
        ("halo-infinite", "Halo Infinite", "PC", "xbox", "هیلو"),
        ("destiny-2", "Destiny 2", "PC", "bungie", "دستینی ۲"),
        ("marathon", "Marathon", "PC", "marathon", "ماراتن بانجی"),
        ("team-fortress", "Team Fortress 2", "P", "steam", "TF2 تیم فورترس"),
        ("counter-strike-source", "Counter-Strike: Source", "P", "steam", "CSS کانتر سورس"),
        ("deadlock", "Deadlock", "P", "steam", "ددلاک ولو"),
        ("splitgate", "SPLITGATE: Arena Reloaded", "PC", "splitgate", "Splitgate 2 اسپلیت گیت"),
        ("delta-force", "Delta Force", "PCM", "delta-force", "دلتا فورس"),
        ("arena-breakout", "Arena Breakout", "M", "arena-breakout", "آرنا بریک اوت"),
        ("arena-breakout-infinite", "Arena Breakout: Infinite", "P", "arena-breakout", "ABI"),
        ("blood-strike", "Blood Strike", "PM", "blood-strike", "بلاد استرایک"),
        ("free-fire", "Free Fire / Free Fire MAX", "M", "garena", "فری فایر"),
        ("fragpunk", "FragPunk", "PC", "heroes", "فرگ پانک"),
        ("enlisted", "Enlisted", "PC", "crossout", "انلیستد"),
        ("war-thunder", "War Thunder", "PC", "crossout", "وار تاندر"),
        ("war-thunder-mobile", "War Thunder Mobile", "M", "crossout", "وار تاندر موبایل"),
        ("world-of-tanks", "World of Tanks", "P", "wargaming", "WOT ورلد تانکس"),
        ("world-of-tanks-blitz", "World of Tanks Blitz", "PCM", "wargaming", "WOTB"),
        ("world-of-warships", "World of Warships", "PC", "wargaming", "WOWS"),
        ("sniper-elite", "Sniper Elite: Resistance", "PC", "steam", "اسنایپر الیت"),
        ("gears-5", "Gears 5", "PC", "xbox", "گیرز"),
        ("the-division-2", "Tom Clancy’s The Division 2", "PC", "ubisoft", "دیویژن"),
        ("ghost-recon", "Ghost Recon Breakpoint", "PC", "ubisoft", "گوست ریکان"),
        ("titanfall", "Titanfall 2", "PC", "ea", "تایتان فال"),
        ("crossout", "Crossout", "PC", "crossout", "کراس اوت"),
    ),
    "sports": (
        ("ea-fc", "EA SPORTS FC", "PC", "ea", "FIFA FC25 FC26 FC27 فیفا اف سی"),
        ("fc-mobile", "EA SPORTS FC Mobile", "M", "ea", "فیفا موبایل"),
        ("efootball", "eFootball", "PCM", "efootball", "PES پی اس ای فوتبال"),
        ("rocket-league", "Rocket League", "PC", "epic", "راکت لیگ"),
        ("rocket-league-sideswipe", "Rocket League Sideswipe", "M", "epic", "سایدسوایپ"),
        ("nba2k", "NBA 2K", "PC", "nba2k", "بسکتبال ان بی ای"),
        ("wwe2k", "WWE 2K", "PC", "nba2k", "کشتی کج"),
        ("madden", "Madden NFL", "PC", "ea", "مدن"),
        ("nhl", "EA SPORTS NHL", "C", "ea", "هاکی"),
        ("ufc", "EA SPORTS UFC", "C", "ea", "یو اف سی"),
        ("forza-horizon", "Forza Horizon", "PC", "forza xbox", "فورزا هورایزن"),
        ("forza-motorsport", "Forza Motorsport", "PC", "forza xbox", "فورزا موتور اسپرت"),
        ("gran-turismo", "Gran Turismo 7", "C", "playstation", "GT7 گرن توریسمو"),
        ("f1", "EA SPORTS F1", "PC", "ea", "فرمول یک"),
        ("iracing", "iRacing", "P", "racing", "آی ریسینگ"),
        ("assetto-corsa", "Assetto Corsa Competizione", "PC", "racing", "ACC استو کورسا"),
        ("trackmania", "Trackmania", "PC", "racing ubisoft", "ترک مانیا"),
        ("the-crew", "The Crew Motorfest", "PC", "ubisoft", "کرو موتورفست"),
        ("need-for-speed", "Need for Speed Unbound", "PC", "ea", "NFS نید فور اسپید"),
        ("street-fighter", "Street Fighter 6", "PC", "fighting", "SF6 استریت فایتر"),
        ("tekken", "TEKKEN 8", "PC", "fighting", "تکن تیکن"),
        ("mortal-kombat", "Mortal Kombat 1", "PC", "fighting", "MK1 مورتال کامبت"),
        ("guilty-gear", "Guilty Gear Strive", "PC", "steam", "گیلتی گیر"),
        ("brawlhalla", "Brawlhalla", "PCM", "ubisoft", "براولهالا"),
        ("smash", "Super Smash Bros. Ultimate", "C", "nintendo", "اسمش"),
        ("mario-kart", "Mario Kart 8 Deluxe / Mario Kart World", "C", "nintendo", "ماریو کارت"),
        ("splatoon", "Splatoon 3", "C", "nintendo", "اسپلاتون"),
    ),
    "rpg": (
        ("wow", "World of Warcraft / Classic", "P", "battle", "WoW وارکرفت"),
        ("diablo-4", "Diablo IV", "PC", "battle", "دیابلو ۴"),
        ("diablo-immortal", "Diablo Immortal", "PM", "battle", "دیابلو ایمورتال"),
        ("ffxiv", "Final Fantasy XIV Online", "PC", "square", "FFXIV فاینال فانتزی"),
        ("poe", "Path of Exile", "PC", "poe", "PoE"),
        ("poe2", "Path of Exile 2", "PC", "poe", "PoE2"),
        ("guild-wars", "Guild Wars 2", "P", "guild-wars", "GW2"),
        ("black-desert", "Black Desert Online", "PC", "black-desert", "BDO بلک دزرت"),
        ("albion", "Albion Online", "PM", "albion", "آلبیون"),
        ("eso", "The Elder Scrolls Online", "PC", "elder-scrolls-online", "ESO الدر اسکرولز"),
        ("lost-ark", "Lost Ark", "P", "lost-ark", "لاست آرک"),
        ("throne", "THRONE AND LIBERTY", "PC", "throne", "ترون اند لیبرتی"),
        ("runescape", "RuneScape", "PM", "runescape", "رون اسکیپ"),
        ("osrs", "Old School RuneScape", "PM", "runescape", "OSRS"),
        ("eve", "EVE Online", "P", "eve", "ایو آنلاین"),
        ("star-citizen", "Star Citizen", "P", "star-citizen", "استار سیتیزن"),
        ("genshin", "Genshin Impact", "PCM", "hoyo", "گنشین گن شین"),
        ("star-rail", "Honkai: Star Rail", "PCM", "hoyo", "هونکای استار ریل"),
        ("zenless", "Zenless Zone Zero", "PCM", "genshin-platform", "ZZZ"),
        ("wuthering", "Wuthering Waves", "PCM", "wuthering-waves", "WuWa"),
        ("warframe", "Warframe", "PCM", "warframe", "وارفریم"),
        ("fallout-76", "Fallout 76", "PC", "bethesda", "فال اوت"),
        ("gta-online", "Grand Theft Auto Online", "PC", "rockstar", "GTA V جی تی ای"),
        ("fivem", "FiveM", "P", "rockstar", "فایوم فایو ام"),
        ("red-dead", "Red Dead Online", "PC", "rockstar", "RDR2 رد دد"),
    ),
    "coop": (
        ("helldivers", "Helldivers 2", "PC", "helldivers steam", "هل دایورز"),
        ("sea-of-thieves", "Sea of Thieves", "PC", "sea-of-thieves xbox", "سیاو تیوز"),
        ("dayz", "DayZ", "PC", "dayz steam", "دی زی دی زد"),
        ("rust", "Rust / Rust Console Edition", "PC", "rust steam", "راست"),
        ("ark", "ARK: Survival Ascended", "PC", "steam", "آرک"),
        ("palworld", "Palworld", "PC", "palworld", "پال ورلد"),
        ("minecraft-java", "Minecraft: Java Edition", "P", "minecraft", "ماینکرفت جاوا"),
        ("minecraft-bedrock", "Minecraft: Bedrock Edition", "PCM", "minecraft xbox", "ماینکرفت بدراک Realms"),
        ("roblox", "Roblox", "PCM", "roblox", "روبلاکس"),
        ("dead-by-daylight", "Dead by Daylight", "PC", "dead-by-daylight", "DBD دد بای دی لایت"),
        ("phasmophobia", "Phasmophobia", "PC", "steam", "فسموفوبیا"),
        ("lethal-company", "Lethal Company", "P", "steam", "لیتال کمپانی"),
        ("repo-game", "R.E.P.O.", "P", "steam", "REPO ریپو"),
        ("valheim", "Valheim", "PC", "steam xbox", "والهایم"),
        ("project-zomboid", "Project Zomboid", "P", "steam", "زامبوید"),
        ("seven-days", "7 Days to Die", "PC", "steam", "سون دیز"),
        ("deep-rock", "Deep Rock Galactic", "PC", "steam xbox", "DRG"),
        ("warhammer-space-marine", "Warhammer 40,000: Space Marine 2", "PC", "warhammer", "اسپیس مارین"),
        ("warhammer-darktide", "Warhammer 40,000: Darktide", "PC", "warhammer steam", "دارک تاید"),
        ("left-4-dead", "Left 4 Dead 2", "P", "steam", "L4D2 لفت فور دد"),
        ("payday", "PAYDAY 2 / PAYDAY 3", "PC", "steam", "پی دی"),
        ("remnant", "Remnant II", "PC", "steam", "رمننت"),
        ("monster-hunter", "Monster Hunter Wilds, World & Rise", "PC", "steam", "مانستر هانتر"),
        ("borderlands", "Borderlands 3 / Borderlands 4", "PC", "borderlands", "بردرلندز"),
        ("naraka", "NARAKA: BLADEPOINT", "PC", "heroes", "ناراکا"),
    ),
    "strategy": (
        ("league", "League of Legends", "P", "riot", "LoL لیگ آو لجندز"),
        ("wild-rift", "League of Legends: Wild Rift", "M", "riot", "وایلد ریفت"),
        ("tft", "Teamfight Tactics", "PM", "riot", "TFT تیم فایت"),
        ("dota2", "Dota 2", "P", "steam", "دوتا"),
        ("mobile-legends", "Mobile Legends: Bang Bang", "M", "mobile-legends", "MLBB موبایل لجندز"),
        ("honor-of-kings", "Honor of Kings", "M", "honor-of-kings", "HoK آنر آف کینگز"),
        ("pokemon-unite", "Pokémon UNITE", "CM", "pokemon", "پوکمون یونایت"),
        ("hearthstone", "Hearthstone", "PM", "battle", "هارت استون"),
        ("starcraft", "StarCraft II", "P", "battle", "استارکرفت"),
        ("age-of-empires", "Age of Empires II / IV", "PC", "xbox steam", "AOE عصر امپراتوری‌ها"),
        ("civilization", "Sid Meier’s Civilization VI / VII", "PC", "nba2k steam", "تمدن Civ"),
        ("clash-of-clans", "Clash of Clans", "M", "supercell", "کلش آف کلنز"),
        ("clash-royale", "Clash Royale", "M", "supercell", "کلش رویال"),
        ("brawl-stars", "Brawl Stars", "M", "supercell", "براول استارز"),
        ("boom-beach", "Boom Beach", "M", "supercell", "بوم بیچ"),
    ),
    "casual": (
        ("fall-guys", "Fall Guys", "PC", "epic", "فال گایز"),
        ("stumble-guys", "Stumble Guys", "PCM", "stumble-guys", "استامبل گایز"),
        ("among-us", "Among Us", "PCM", "party", "امانگ آس"),
        ("palia", "Palia", "PC", "party", "پالیا"),
        ("pokemon-go", "Pokémon GO", "M", "pokemon", "پوکمون گو"),
        ("pokemon-competitive", "Pokémon Scarlet / Violet", "C", "pokemon nintendo", "پوکمون اسکارلت"),
        ("sky", "Sky: Children of the Light", "PCM", "thatskygame", "اسکای"),
        ("geometry-dash", "Geometry Dash", "PM", "geometry-dash", "جئومتری دش"),
        ("animal-crossing", "Animal Crossing: New Horizons", "C", "nintendo", "انیمال کراسینگ"),
        ("party-animals", "Party Animals", "PC", "steam xbox", "پارتی انیمالز"),
    ),
}

GAME_TITLES = {row[0]: (group, *row[1:]) for group, rows in GAME_ROWS.items() for row in rows}


def game_catalog():
    titles = [{"id": key, "title": title, "group": group, "platforms": list(platforms),
               "sdr": key == "cs2",
               "bundles": bundles.split(), "aliases": aliases}
              for key, (group, title, platforms, bundles, aliases) in GAME_TITLES.items()]
    return {"groups": GAME_GROUPS, "titles": titles, "bundles": {
        key: {"name": SERVICES[key][0], "domains": list(SERVICES[key][1]), "support": SUPPORT.get(key)}
        for key in dict.fromkeys(bundle for row in titles for bundle in row["bundles"])
    }}


def bundle_aliases():
    aliases = {}
    for game_id, (_, title, _, bundles, terms) in GAME_TITLES.items():
        for key in bundles.split():
            aliases.setdefault(key, []).append(f"{game_id} {title} {terms}")
    return aliases


BUNDLE_ALIASES = bundle_aliases()


def catalog():
    return [{"id": key, "label": label, "domains": list(domains), "group": group,
             "exact": key in EXACT_SERVICES, "support": SUPPORT.get(key),
             "aliases": BUNDLE_ALIASES.get(key, [])}
            for group, (_, packages) in GROUPS.items() for key, (label, domains) in packages.items()]


@lru_cache(maxsize=32)
def service_domains(packages):
    exact, suffix = set(), set()
    for package in packages:
        rules = exact if package in EXACT_SERVICES else suffix
        rules.update(SERVICES[package][1])
    return exact, suffix


def approved_host(host, services):
    if not services or not HOSTNAME.fullmatch(host):
        return False
    exact, suffix = service_domains(tuple(services))
    if host in exact:
        return True
    while host:
        if host in suffix:
            return True
        host = host.partition(".")[2]
    return False
