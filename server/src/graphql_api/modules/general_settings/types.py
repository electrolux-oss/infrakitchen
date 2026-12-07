import strawberry


@strawberry.type
class GeneralSettingsType:
    # shown after InfraKitchen, which every platform name keeps; empty for none
    platform_name_suffix: str


@strawberry.input
class GeneralSettingsInput:
    platform_name_suffix: str
