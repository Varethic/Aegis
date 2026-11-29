from src.providers import curseforge, hangar, modrinth, spiget

sources = {
    "modrinth": modrinth,
    "curseforge": curseforge,
    "hangar": hangar,
    "spiget": spiget,
}

kinds = {
    "mod": ["modrinth", "curseforge"],
    "plugin": ["modrinth", "curseforge", "hangar", "spiget"],
}
