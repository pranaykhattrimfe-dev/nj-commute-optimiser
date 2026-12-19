from njcommute.sources.geocode import normalise_street, split_address


def test_abbreviations():
    assert normalise_street("Eastbrook Ter") == normalise_street("Eastbrook Terrace") == "eastbrook terrace"


def test_sixth_avenue():
    assert normalise_street("6th Ave") == "avenue of the americas"
    assert normalise_street("AVE OF THE AMERICAS") == "avenue of the americas"


def test_split():
    assert split_address("34 Tanglewood Dr") == ("34", "tanglewood drive")
