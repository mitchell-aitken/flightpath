#!/usr/bin/env python3

import shortest_dist

# Test the enhanced KML parsing
kml_file = '2025_04_03 Marathon_LDAR_Site_Listing.kml'

print(f"Testing KML parsing on: {kml_file}")
print("-" * 50)

try:
    coordinates, names, folder_paths, categories, fids = shortest_dist.extract_coordinates_from_kml(kml_file)
    
    print(f"\nSUCCESS: Extracted {len(coordinates)} points:")
    print("-" * 50)
    
    for i in range(min(15, len(coordinates))):
        print(f"{i+1:2d}. {names[i]:<25} (FID: {fids[i]:<10}) - {folder_paths[i]}")
    
    if len(coordinates) > 15:
        print(f"... and {len(coordinates) - 15} more points")
        
    # Test specific names to verify parsing worked
    unique_names = set(names)
    if "Unnamed Placemark" in unique_names:
        unnamed_count = names.count("Unnamed Placemark")
        print(f"\nWARNING: Still have {unnamed_count} 'Unnamed Placemark' entries")
    else:
        print(f"\nEXCELLENT: No 'Unnamed Placemark' entries found!")
        
    print(f"\nTotal unique names: {len(unique_names)}")
    print(f"Sample names: {list(unique_names)[:10]}")
    
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc() 