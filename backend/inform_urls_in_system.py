urls = open("backend"/"listedURLS.txt").read()
safe_names = municipality_names.keys()
for url in urls:
    for safe_name in safe_names:
        if safe_name in url:
            add url activ and archived to the json file