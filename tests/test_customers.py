from invoice_extractor.customers import identify_customer


def test_identify_by_printed_name():
    assert identify_customer("TRENDCELL SDN BHD(544047-T) - 1 UTAMA").key == "TRENDCELL"
    assert identify_customer("AEON CO.(M) BHD.").key == "AEON"
    assert identify_customer("TFP RETAIL SDN BHD").key == "TFP"
    assert identify_customer("BEACON MART SDN BHD").key == "BEACON"
    assert identify_customer("SOMEONE ELSE") is None
