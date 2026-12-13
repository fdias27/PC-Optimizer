import pythoncom
import win32com.client


def _execute_query(query, fields):

    locator = win32com.client.Dispatch(
        "WbemScripting.SWbemLocator"
    )

    services = locator.ConnectServer(
        ".",
        r"root\cimv2"
    )

    results = services.ExecQuery(query)

    return [
        {
            field: getattr(item, field)
            for field in fields
        }
        for item in results
    ]


def query_wmi(query, fields):

    pythoncom.CoInitialize()

    try:

        return _execute_query(query, fields)

    finally:

        pythoncom.CoUninitialize()
