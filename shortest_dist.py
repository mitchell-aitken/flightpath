#!/usr/bin/env python3

import os
import zipfile
import numpy as np
from math import radians, cos, sin, asin, sqrt
import time
import random
from lxml import etree
import html
import re
import requests  # For Mapbox API calls
import json
import sys
from dotenv import load_dotenv

# Load a local .env for development. The desktop package asks for a token instead.
if not getattr(sys, 'frozen', False):
    load_dotenv()

def haversine(lon1, lat1, lon2, lat2):
    """
    Calculate the great circle distance between two points 
    on the earth (specified in decimal degrees)
    Returns distance in miles
    """
    # Convert decimal degrees to radians
    lon1, lat1, lon2, lat2 = map(radians, [lon1, lat1, lon2, lat2])
    
    # Haversine formula
    dlon = lon2 - lon1
    dlat = lat2 - lat1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * asin(sqrt(a))
    r = 3956  # Radius of earth in miles
    return c * r

# Matrix API functions removed - no longer needed since we use haversine + multipliers

def _parse_html_description_for_fields(html_content):
    """Helper to extract specific fields (FID, NAME, LATITUDE, LONGITUDE) from HTML description."""
    fields = {'FID': None, 'NAME': None, 'LATITUDE': None, 'LONGITUDE': None}
    if not html_content or not isinstance(html_content, str) or not html_content.strip():
        return fields

    try:
        html_tree = etree.HTML(html_content)
        if html_tree is not None:
            # Method 1: Try to find fields in table cells (most common pattern)
            cells = html_tree.xpath('//td | //th')
            for i, cell in enumerate(cells):
                if cell.text is not None:
                    text = cell.text.strip().upper()
                    # Check for known field names and get the next cell's value
                    if text in ['FID', 'FEATURE ID', 'FEATURE_ID', 'ID', 'OBJECT_ID'] and i + 1 < len(cells) and cells[i+1].text is not None:
                        if fields['FID'] is None: 
                            fields['FID'] = cells[i+1].text.strip()
                    elif text in ['NAME', 'SITE_NAME', 'LOCATION_NAME', 'POINT_NAME', 'FEATURE_NAME'] and i + 1 < len(cells) and cells[i+1].text is not None:
                        if fields['NAME'] is None: 
                            fields['NAME'] = cells[i+1].text.strip()
                    elif text in ['LATITUDE', 'LAT', 'Y'] and i + 1 < len(cells) and cells[i+1].text is not None:
                        try: 
                            fields['LATITUDE'] = float(cells[i+1].text.strip())
                        except ValueError: 
                            pass
                    elif text in ['LONGITUDE', 'LON', 'LONG', 'X'] and i + 1 < len(cells) and cells[i+1].text is not None:
                        try: 
                            fields['LONGITUDE'] = float(cells[i+1].text.strip())
                        except ValueError: 
                            pass
            
            # Method 2: Try looking for key:value patterns in any text elements
            if not any(fields.values()):
                all_text = ' '.join(html_tree.xpath('//text()'))
                
                # Enhanced regex patterns for field extraction
                patterns = {
                    'FID': [
                        r'(?:FID|Feature\s*ID|Feature_ID|ID|Object\s*ID)[:\s]*([A-Za-z0-9_.-]+)',
                        r'(?:FID|Feature\s*ID|Feature_ID|ID|Object\s*ID)\s*[=:]\s*([A-Za-z0-9_.-]+)'
                    ],
                    'NAME': [
                        r'(?:NAME|Site\s*Name|Location\s*Name|Point\s*Name|Feature\s*Name)[:\s]*([^<\n\r]+?)(?:\s*<|$|\n|\r)',
                        r'(?:NAME|Site\s*Name|Location\s*Name|Point\s*Name|Feature\s*Name)\s*[=:]\s*([^<\n\r]+?)(?:\s*<|$|\n|\r)'
                    ],
                    'LATITUDE': [
                        r'(?:LATITUDE|Lat|Y)[:\s]*([+-]?\d*\.?\d+)',
                        r'(?:LATITUDE|Lat|Y)\s*[=:]\s*([+-]?\d*\.?\d+)'
                    ],
                    'LONGITUDE': [
                        r'(?:LONGITUDE|Lon|Long|X)[:\s]*([+-]?\d*\.?\d+)',
                        r'(?:LONGITUDE|Lon|Long|X)\s*[=:]\s*([+-]?\d*\.?\d+)'
                    ]
                }
                
                for field_name, pattern_list in patterns.items():
                    if fields[field_name] is None:
                        for pattern in pattern_list:
                            match = re.search(pattern, all_text, re.IGNORECASE)
                            if match:
                                try:
                                    if field_name in ['LATITUDE', 'LONGITUDE']:
                                        fields[field_name] = float(match.group(1).strip())
                                    else:
                                        fields[field_name] = match.group(1).strip()
                                    break
                                except (ValueError, IndexError):
                                    continue

    except Exception as e:
        print(f"Debug - Error parsing HTML description for fields: {e}")
    return fields

def nearest_neighbor_tsp_with_fixed_points(distances, num_points, fixed_start_idx=None, fixed_end_idx=None):
    """
    Generates a path using a nearest neighbor heuristic, respecting fixed start and/or end points.
    Points are 0-indexed.
    Returns a list of indices forming the path and the total distance.
    """
    if num_points == 0:
        return [], 0
    if num_points == 1:
        # If it's a fixed point, the path is just that point.
        # If fixed_start_idx is 0 (the only point), path is [0]
        return [0 if fixed_start_idx is None else fixed_start_idx], 0

    path = []
    remaining_points = set(range(num_points))
    current_point = -1

    # Handle fixed start point
    if fixed_start_idx is not None:
        current_point = fixed_start_idx
        path.append(current_point)
        if current_point in remaining_points:
            remaining_points.remove(current_point)
    else: # No fixed start, pick a starting point (e.g., 0)
        current_point = 0 
        path.append(current_point)
        if current_point in remaining_points:
            remaining_points.remove(current_point)
    
    # Points to visit before potentially hitting a fixed end point
    points_to_visit_before_end = set(remaining_points)
    if fixed_end_idx is not None and fixed_end_idx in points_to_visit_before_end:
        # Don't visit the fixed end point as part of the "intermediate" points
        points_to_visit_before_end.remove(fixed_end_idx)

    # Build path for intermediate points
    temp_current_point = current_point
    while points_to_visit_before_end:
        if not points_to_visit_before_end: break
        nearest_neighbor = min(points_to_visit_before_end, key=lambda p: distances[temp_current_point][p])
        path.append(nearest_neighbor)
        points_to_visit_before_end.remove(nearest_neighbor)
        if nearest_neighbor in remaining_points: # Should always be true here
            remaining_points.remove(nearest_neighbor)
        temp_current_point = nearest_neighbor
    
    # Handle fixed end point
    if fixed_end_idx is not None:
        # If the fixed end point is what's left in remaining_points, or it's not in path, add it.
        if fixed_end_idx in remaining_points or fixed_end_idx not in path:
            if fixed_end_idx in remaining_points: # Add it as the next logical step
                 path.append(fixed_end_idx)
                 remaining_points.remove(fixed_end_idx)
            # If it's not in remaining but also not last in path, force it to be last
            elif path[-1] != fixed_end_idx:
                if fixed_end_idx in path: # remove if it was visited "too early"
                    path = [p for p in path if p != fixed_end_idx]
                path.append(fixed_end_idx)

    # Add any truly remaining points (should be empty if logic is correct and all points were connected)
    # This is a fallback, this loop should ideally not run if all points are part of one component.
    temp_current_point = path[-1] if path else -1
    while remaining_points:
        if temp_current_point == -1 and remaining_points: # Path was empty, start with one
            temp_current_point = remaining_points.pop()
            path.append(temp_current_point)
            if not remaining_points: break

        nearest_neighbor = min(remaining_points, key=lambda p: distances[temp_current_point][p])
        path.append(nearest_neighbor)
        remaining_points.remove(nearest_neighbor)
        temp_current_point = nearest_neighbor
        
    total_distance = 0
    if len(path) > 1:
        total_distance = sum(distances[path[i]][path[i+1]] for i in range(len(path)-1))
    
    # Final check: ensure start and end points are correctly placed if path has points
    # This handles cases like 2 points total where start=A, end=B. Path should be [A,B]
    # Or if start=A, end=A, path should be [A]
    if path: # only if path is not empty
        if fixed_start_idx is not None and path[0] != fixed_start_idx:
            if fixed_start_idx in path: # if it's elsewhere, remove it
                path = [p for p in path if p != fixed_start_idx]
            path.insert(0, fixed_start_idx) # place it at start

        if fixed_end_idx is not None and path[-1] != fixed_end_idx:
            if fixed_end_idx in path: # if it's elsewhere, remove it
                path = [p for p in path if p != fixed_end_idx]
            path.append(fixed_end_idx) # place it at end
        
        # Recalculate distance if path was manipulated by forcing start/end
        if len(path) > 1:
            total_distance = sum(distances[path[i]][path[i+1]] for i in range(len(path)-1))
        else: # path has 1 point
            total_distance = 0
    
    # Special case: start and end are the same, and only one unique point was involved
    if fixed_start_idx is not None and fixed_end_idx is not None and fixed_start_idx == fixed_end_idx:
        if len(path) > 1 and len(set(path)) == 1: # e.g. path was [0,0]
             path = [fixed_start_idx]
             total_distance = 0
        elif not path: # No points at all but start/end are defined as same
            path = [fixed_start_idx]
            total_distance = 0

    return path, total_distance

def extract_kml_from_kmz(kmz_file, output_dir="."):
    """Extract KML from a KMZ file"""
    kml_filename = None
    try:
        # Extract base name without extension
        base_name = os.path.splitext(os.path.basename(kmz_file))[0]
        kml_filename = f"{base_name}.kml"
        output_path = os.path.join(output_dir, kml_filename)
        
        # Open the KMZ file as a zip file
        with zipfile.ZipFile(kmz_file, 'r') as zip_ref:
            # KMZ files typically contain a doc.kml file
            kml_file_in_zip = None
            for file in zip_ref.namelist():
                if file.endswith('.kml'):
                    kml_file_in_zip = file
                    break
            
            if kml_file_in_zip:
                with zip_ref.open(kml_file_in_zip) as f:
                    kml_content = f.read()
                    
                # Write the KML content to a file
                with open(output_path, 'wb') as f:
                    f.write(kml_content)
                    
                print(f"Extracted KML to {output_path}")
            else:
                print(f"No KML file found in {kmz_file}")
                kml_filename = None
                
    except Exception as e:
        print(f"Error extracting KML from {kmz_file}: {e}")
        kml_filename = None
        
    return kml_filename

def extract_coordinates_from_kml(kml_file):
    """Extract coordinates from a KML file with support for nested folders"""
    coordinates = []
    names = []
    folder_paths = []
    categories = []  # To store the category of each point
    placemark_ids = []  # To store the ID of each placemark
    fids = [] # To store FID for each point
    
    try:
        # Define all required namespaces
        ns = {
            'kml': 'http://www.opengis.net/kml/2.2',
            'gx': 'http://www.google.com/kml/ext/2.2',
            'atom': 'http://www.w3.org/2005/Atom',
            'xsi': 'http://www.w3.org/2001/XMLSchema-instance',
            'xsd': 'http://www.w3.org/2001/XMLSchema'
        }
        
        # Create a parser that can handle XML schema validation
        parser = etree.XMLParser(strip_cdata=False, resolve_entities=False, no_network=True, recover=True)
        
        # First read the file content to handle any namespace issues
        with open(kml_file, 'r', encoding='utf-8') as f:
            content = f.read()
            
        # Add any missing namespace declarations
        if 'xmlns:xsi=' not in content and 'xsi:schemaLocation' in content:
            content = content.replace('<kml ', '<kml xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" ')
        
        # Parse the content
        root = etree.fromstring(content.encode('utf-8'), parser)
        
        def process_element(element, current_path=[], category=None):
            """Recursively process KML elements to find coordinates"""
            # Get element name - try both with and without namespace
            name_elem = element.find('.//name') or element.find('name') or element.find('kml:name', namespaces=ns)
            current_name = None
            
            if name_elem is not None and name_elem.text is not None:
                current_name = name_elem.text.strip()
                print(f"Debug - Found element name: '{current_name}' at path: {'/'.join(current_path)}")

            if current_name:
                new_path = current_path + [current_name]
                # Example category logic, adjust as needed for your KML structure
                if len(new_path) >= 2 and new_path[0].lower() == 'infrastructure' and new_path[1].lower() == 'infrastructure':
                    current_category = new_path[2] if len(new_path) > 2 else new_path[1]
                elif len(new_path) == 1 and new_path[0].lower() == 'infrastructure': # Top level 'Infrastructure' folder
                    current_category = "Infrastructure" # Default or take from folder name
                else:
                    current_category = category # Inherit category
            else:
                new_path = current_path
                current_category = category

            # Process Placemarks directly under the current element
            # Use both namespaced and non-namespaced xpath
            placemark_elements = (element.xpath('./kml:Placemark', namespaces=ns) + 
                                element.xpath('./Placemark') + 
                                element.findall('Placemark') + 
                                element.findall('kml:Placemark', namespaces=ns))
            
            # Remove duplicates while preserving order
            unique_placemarks = []
            seen_placemarks = set()
            for pm in placemark_elements:
                pm_id = id(pm)  # Use object id to identify unique elements
                if pm_id not in seen_placemarks:
                    unique_placemarks.append(pm)
                    seen_placemarks.add(pm_id)

            for placemark in unique_placemarks:
                placemark_id = placemark.get('id', '')
                
                # ENHANCED NAME EXTRACTION - Try multiple methods with improved namespace handling
                p_name = None
                
                # Method 1: Direct <name> element (most common) - try multiple approaches
                name_candidates = [
                    placemark.find('name'),
                    placemark.find('kml:name', namespaces=ns),
                    placemark.find('.//name'),
                    placemark.find('.//kml:name', namespaces=ns)
                ]
                
                for name_elem in name_candidates:
                    if name_elem is not None and name_elem.text is not None and name_elem.text.strip():
                        p_name = name_elem.text.strip()
                        print(f"Debug - Found placemark name via direct search: '{p_name}'")
                        break
                
                # Method 2: Try ExtendedData/SchemaData/SimpleData first (often has clean names)
                if not p_name or p_name.lower() in ['unnamed placemark', '']:
                    simple_data_xpath_variants = [
                        './/kml:ExtendedData/kml:SchemaData/kml:SimpleData',
                        './/ExtendedData/SchemaData/SimpleData',
                        './/kml:ExtendedData//kml:SimpleData',
                        './/ExtendedData//SimpleData'
                    ]
                    
                    for xpath_expr in simple_data_xpath_variants:
                        try:
                            simple_data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                            for data in simple_data_elements:
                                data_name = data.get('name', '').upper()
                                if data_name in ['NAME', 'SITE_NAME', 'LOCATION_NAME', 'POINT_NAME', 'FEATURE_NAME'] and data.text:
                                    p_name = data.text.strip()
                                    print(f"Debug - Found NAME in SimpleData ({data_name}): {p_name}")
                                    break
                            if p_name:
                                break
                        except Exception as e:
                            print(f"Debug - XPath failed: {xpath_expr}, error: {e}")
                            continue
                
                # Method 3: Try ExtendedData/Data elements (Google Earth style)
                if not p_name or p_name.lower() in ['unnamed placemark', '']:
                    data_xpath_variants = [
                        './/kml:ExtendedData/kml:Data',
                        './/ExtendedData/Data',
                        './/kml:ExtendedData//kml:Data', 
                        './/ExtendedData//Data'
                    ]
                    
                    for xpath_expr in data_xpath_variants:
                        try:
                            data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                            for data in data_elements:
                                data_name = data.get('name', '').upper()
                                if data_name in ['NAME', 'SITE_NAME', 'LOCATION_NAME', 'POINT_NAME', 'FEATURE_NAME']:
                                    value_candidates = [
                                        data.find('kml:value', namespaces=ns),
                                        data.find('value'),
                                        data.find('.//value'),
                                        data.find('.//kml:value', namespaces=ns)
                                    ]
                                    for value_elem in value_candidates:
                                        if value_elem is not None and value_elem.text:
                                            p_name = value_elem.text.strip()
                                            print(f"Debug - Found NAME in Data element ({data_name}): {p_name}")
                                            break
                                    if p_name:
                                        break
                            if p_name:
                                break
                        except Exception as e:
                            print(f"Debug - XPath failed: {xpath_expr}, error: {e}")
                            continue
                
                # Method 4: Try description parsing (fallback)
                if not p_name or p_name.lower() in ['unnamed placemark', '']:
                    desc_candidates = [
                        placemark.find('description'),
                        placemark.find('kml:description', namespaces=ns),
                        placemark.find('.//description'),
                        placemark.find('.//kml:description', namespaces=ns)
                    ]
                    
                    for desc_elem in desc_candidates:
                        if desc_elem is not None:
                            try:
                                desc_content = ''.join(desc_elem.xpath('.//text()'))
                                if desc_content and desc_content.strip():
                                    description_fields = _parse_html_description_for_fields(desc_content)
                                    if description_fields.get('NAME'):
                                        p_name = description_fields['NAME']
                                        print(f"Debug - Found NAME in description: {p_name}")
                                        break
                            except Exception as e:
                                print(f"Debug - Description parsing failed: {e}")
                                continue
                
                # Method 5: Use folder hierarchy as name context (new approach)
                if not p_name or p_name.lower() in ['unnamed placemark', '']:
                    if new_path and len(new_path) > 0:
                        # Use the last folder name as a base, but this is still not ideal
                        folder_context = new_path[-1]
                        p_name = f"Point in {folder_context}"
                        print(f"Debug - Using folder context for unnamed point: {p_name}")
                
                # Final fallback
                if not p_name:
                    p_name = "Unnamed Placemark"
                    print(f"Debug - Using final fallback name: {p_name}")
                
                coords_extracted_for_this_placemark = False
                lon_val, lat_val = None, None
                extracted_fid = None # For current placemark
                description_fields = {} # Store fields parsed from description

                # ENHANCED FID EXTRACTION - Try multiple sources
                # Try to get FID from multiple sources
                simple_data_xpath_variants = [
                    './/kml:ExtendedData/kml:SchemaData/kml:SimpleData',
                    './/ExtendedData/SchemaData/SimpleData',
                    './/kml:ExtendedData//kml:SimpleData',
                    './/ExtendedData//SimpleData'
                ]
                
                for xpath_expr in simple_data_xpath_variants:
                    try:
                        simple_data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                        for data in simple_data_elements:
                            data_name = data.get('name', '').upper()
                            if data_name in ['FID', 'FEATURE_ID', 'ID', 'OBJECT_ID'] and data.text:
                                extracted_fid = data.text.strip()
                                print(f"Debug - Found FID in SimpleData ({data_name}): {extracted_fid}")
                                break
                        if extracted_fid:
                            break
                    except Exception as e:
                        print(f"Debug - FID XPath failed: {xpath_expr}, error: {e}")
                        continue
                
                # Try Data elements for FID
                if not extracted_fid:
                    data_xpath_variants = [
                        './/kml:ExtendedData/kml:Data',
                        './/ExtendedData/Data',
                        './/kml:ExtendedData//kml:Data',
                        './/ExtendedData//Data'
                    ]
                    
                    for xpath_expr in data_xpath_variants:
                        try:
                            data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                            for data in data_elements:
                                data_name = data.get('name', '').upper()
                                if data_name in ['FID', 'FEATURE_ID', 'ID', 'OBJECT_ID']:
                                    value_candidates = [
                                        data.find('kml:value', namespaces=ns),
                                        data.find('value'),
                                        data.find('.//value'),
                                        data.find('.//kml:value', namespaces=ns)
                                    ]
                                    for value_elem in value_candidates:
                                        if value_elem is not None and value_elem.text:
                                            extracted_fid = value_elem.text.strip()
                                            print(f"Debug - Found FID in Data element ({data_name}): {extracted_fid}")
                                            break
                                    if extracted_fid:
                                        break
                            if extracted_fid:
                                break
                        except Exception as e:
                            print(f"Debug - FID XPath failed: {xpath_expr}, error: {e}")
                            continue
                
                # Fallback to placemark ID attribute
                if not extracted_fid and placemark_id:
                    extracted_fid = placemark_id
                
                # Attempt to parse description for all fields if needed
                if not extracted_fid:
                    desc_candidates = [
                        placemark.find('description'),
                        placemark.find('kml:description', namespaces=ns),
                        placemark.find('.//description'),
                        placemark.find('.//kml:description', namespaces=ns)
                    ]
                    
                    for desc_elem in desc_candidates:
                        if desc_elem is not None:
                            try:
                                desc_content = ''.join(desc_elem.xpath('.//text()'))
                                if desc_content and desc_content.strip():
                                    description_fields = _parse_html_description_for_fields(desc_content)
                                    if description_fields.get('FID'):
                                        extracted_fid = description_fields['FID']
                                        break
                            except Exception as e:
                                print(f"Debug - FID description parsing failed: {e}")
                                continue

                # COORDINATE EXTRACTION - Enhanced to try multiple methods
                # Method 1: Check if coordinates were already found in SimpleData/Data elements
                if not coords_extracted_for_this_placemark:
                    # Try SimpleData for coordinates
                    for xpath_expr in simple_data_xpath_variants:
                        try:
                            simple_data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                            for data in simple_data_elements:
                                data_name = data.get('name', '').upper()
                                if data_name in ['LATITUDE', 'LAT', 'Y'] and data.text:
                                    try:
                                        lat_val = float(data.text.strip())
                                    except ValueError:
                                        pass
                                elif data_name in ['LONGITUDE', 'LON', 'LONG', 'X'] and data.text:
                                    try:
                                        lon_val = float(data.text.strip())
                                    except ValueError:
                                        pass
                            if lat_val is not None and lon_val is not None:
                                coords_extracted_for_this_placemark = True
                                break
                        except Exception as e:
                            print(f"Debug - Coordinate XPath failed: {xpath_expr}, error: {e}")
                            continue
                    
                    # Try Data elements for coordinates
                    if lat_val is None or lon_val is None:
                        for xpath_expr in data_xpath_variants:
                            try:
                                data_elements = placemark.xpath(xpath_expr, namespaces=ns)
                                for data in data_elements:
                                    data_name = data.get('name', '').upper()
                                    if data_name in ['LATITUDE', 'LAT', 'Y']:
                                        value_candidates = [
                                            data.find('kml:value', namespaces=ns),
                                            data.find('value'),
                                            data.find('.//value'),
                                            data.find('.//kml:value', namespaces=ns)
                                        ]
                                        for value_elem in value_candidates:
                                            if value_elem is not None and value_elem.text:
                                                try:
                                                    lat_val = float(value_elem.text.strip())
                                                    break
                                                except ValueError:
                                                    pass
                                    elif data_name in ['LONGITUDE', 'LON', 'LONG', 'X']:
                                        value_candidates = [
                                            data.find('kml:value', namespaces=ns),
                                            data.find('value'),
                                            data.find('.//value'),
                                            data.find('.//kml:value', namespaces=ns)
                                        ]
                                        for value_elem in value_candidates:
                                            if value_elem is not None and value_elem.text:
                                                try:
                                                    lon_val = float(value_elem.text.strip())
                                                    break
                                                except ValueError:
                                                    pass
                                if lat_val is not None and lon_val is not None:
                                    coords_extracted_for_this_placemark = True
                                    break
                            except Exception as e:
                                print(f"Debug - Coordinate XPath failed: {xpath_expr}, error: {e}")
                                continue

                # Method 2: Try Point/coordinates (most common method) - enhanced with better xpath
                if not coords_extracted_for_this_placemark:
                    point_xpath_variants = [
                        './/kml:Point/kml:coordinates/text()',
                        './/Point/coordinates/text()',
                        './/kml:Point/kml:coordinates',
                        './/Point/coordinates',
                        './/coordinates/text()',
                        './/coordinates'
                    ]
                    
                    for xpath_expr in point_xpath_variants:
                        try:
                            if xpath_expr.endswith('/text()'):
                                point_coords_result = placemark.xpath(xpath_expr, namespaces=ns)
                                if point_coords_result:
                                    point_coords_text = point_coords_result[0]
                                else:
                                    continue
                            else:
                                point_coords_elements = placemark.xpath(xpath_expr, namespaces=ns)
                                if point_coords_elements:
                                    point_coords_text = point_coords_elements[0].text
                                else:
                                    continue
                            
                            if point_coords_text:
                                try:
                                    parts = point_coords_text.strip().split(',')
                                    if len(parts) >= 2:
                                        lon_val = float(parts[0])
                                        lat_val = float(parts[1])
                                        coords_extracted_for_this_placemark = True
                                        print(f"Debug - Coordinates for {p_name} extracted from Point: {lon_val}, {lat_val}")
                                        break
                                except (ValueError, IndexError) as e:
                                    print(f"Debug - Error parsing Point coordinates for {p_name}: {e}")
                                    continue
                        except Exception as e:
                            print(f"Debug - Point coordinate XPath failed: {xpath_expr}, error: {e}")
                            continue
                
                # Method 3: Try from description parsing (legacy fallback)
                if not coords_extracted_for_this_placemark and description_fields.get('LATITUDE') is not None and description_fields.get('LONGITUDE') is not None:
                    lat_val = description_fields['LATITUDE']
                    lon_val = description_fields['LONGITUDE']
                    coords_extracted_for_this_placemark = True
                    print(f"Debug - Coordinates for {p_name} obtained from description parsing.")

                # Method 4: Final fallback regex on description (least reliable)
                if not coords_extracted_for_this_placemark:
                    desc_candidates = [
                        placemark.find('description'),
                        placemark.find('kml:description', namespaces=ns),
                        placemark.find('.//description'),
                        placemark.find('.//kml:description', namespaces=ns)
                    ]
                    
                    for desc_elem in desc_candidates:
                        if desc_elem is not None:
                            try:
                                desc_content = ''.join(desc_elem.xpath('.//text()')) 
                                if desc_content is not None and desc_content.strip(): 
                                    lat_match = re.search(r'(?:LATITUDE|Lat|lat)[^0-9.-]*([+-]?\d*\.?\d+)', desc_content, re.IGNORECASE)
                                    lon_match = re.search(r'(?:LONGITUDE|Lon|lon|LNG|lng)[^0-9.-]*([+-]?\d*\.?\d+)', desc_content, re.IGNORECASE)
                                    if lat_match and lon_match:
                                        try:
                                            temp_lat_regex = float(lat_match.group(1))
                                            temp_lon_regex = float(lon_match.group(1))
                                            if -90 <= temp_lat_regex <= 90 and -180 <= temp_lon_regex <= 180:
                                                lat_val, lon_val = temp_lat_regex, temp_lon_regex
                                                coords_extracted_for_this_placemark = True
                                                break
                                            else:
                                                pass # Invalid range from regex
                                        except ValueError:
                                            pass # Regex match not a float
                            except Exception as e:
                                print(f"Debug - Description coordinate parsing failed: {e}")
                                continue
                
                if coords_extracted_for_this_placemark and lon_val is not None and lat_val is not None:
                    coordinates.append((lon_val, lat_val))
                    names.append(p_name)
                    folder_paths.append('/'.join(new_path) if new_path else "Root")
                    # Determine category based on folder structure or other logic
                    # The category logic might need refinement based on your KML structure
                    final_category = current_category
                    if not final_category and new_path: # Fallback category to current folder if specific logic didn't set it
                        final_category = new_path[-1]

                    categories.append(final_category) 
                    placemark_ids.append(placemark_id)
                    fids.append(extracted_fid if extracted_fid is not None else "N/A") # Store FID or N/A
                    print(f"✓ Added point '{p_name}' with FID '{extracted_fid if extracted_fid is not None else 'N/A'}' at ({lon_val}, {lat_val})")
                elif not coords_extracted_for_this_placemark:
                    print(f"✗ Could not extract coordinates for Placemark: '{p_name}' in path {'/'.join(new_path)}")

            # Process nested Folders and Documents
            folder_xpath_variants = [
                './kml:Folder',
                './Folder',
                './kml:Document', 
                './Document'
            ]
            
            for xpath_expr in folder_xpath_variants:
                try:
                    child_elements = element.xpath(xpath_expr, namespaces=ns)
                    for child in child_elements:
                        process_element(child, new_path, current_category)
                except Exception as e:
                    print(f"Debug - Folder XPath failed: {xpath_expr}, error: {e}")
                    continue
        
        # Start processing from root
        if root is not None: # Add check for root being None
             process_element(root)
        else:
            print(f"Warning: KML root element not found or KML is empty in {kml_file}")
        
    except Exception as e:
        print(f"Error processing {kml_file}: {e}")
        import traceback
        traceback.print_exc()
    
    return coordinates, names, folder_paths, categories, fids

def find_clusters(distances, threshold=100):
    """
    Find clusters of points that are within threshold distance of each other.
    Uses a very fast grid-based approach.
    """
    n = len(distances)
    if n <= 1:
        return [[0]]
    
    # Start with each point in its own cluster
    clusters = [[i] for i in range(n)]
    
    # Merge clusters if any points are within threshold
    i = 0
    while i < len(clusters):
        j = i + 1
        while j < len(clusters):
            # Check if clusters should be merged
            should_merge = False
            for p1 in clusters[i]:
                if should_merge:
                    break
                for p2 in clusters[j]:
                    if distances[p1][p2] < threshold:
                        should_merge = True
                        break
            
            if should_merge:
                # Merge clusters[j] into clusters[i]
                clusters[i].extend(clusters[j])
                clusters.pop(j)
            else:
                j += 1
        i += 1
    
    return clusters

def cluster_nearby_points(coordinates, names, folder_paths, categories, fids, radius_miles=0.095):
    """
    Cluster points that are within radius_miles of each other (500ft ≈ 0.095 miles).
    Returns representative points for each cluster.
    
    Args:
        coordinates: List of (lon, lat) tuples
        names: List of point names
        folder_paths: List of folder paths
        categories: List of categories
        fids: List of FIDs
        radius_miles: Clustering radius in miles (default 0.095 ≈ 500ft)
    
    Returns:
        Tuple of (clustered_coordinates, clustered_names, clustered_folder_paths, 
                 clustered_categories, clustered_fids, cluster_info)
    """
    if len(coordinates) <= 1:
        return coordinates, names, folder_paths, categories, fids, []
    
    print(f"Clustering {len(coordinates)} points within {radius_miles:.3f} miles ({radius_miles*5280:.0f} feet)")
    
    # Calculate distance matrix for clustering
    n = len(coordinates)
    clusters = []
    used_points = set()
    
    for i in range(n):
        if i in used_points:
            continue
            
        # Start a new cluster with point i
        cluster = [i]
        used_points.add(i)
        
        # Find all points within radius of point i
        for j in range(i + 1, n):
            if j in used_points:
                continue
                
            lon1, lat1 = coordinates[i]
            lon2, lat2 = coordinates[j]
            dist = haversine(lon1, lat1, lon2, lat2)
            
            if dist <= radius_miles:
                cluster.append(j)
                used_points.add(j)
        
        clusters.append(cluster)
    
    print(f"Reduced {len(coordinates)} points to {len(clusters)} clusters")
    
    # Create representative points for each cluster
    clustered_coordinates = []
    clustered_names = []
    clustered_folder_paths = []
    clustered_categories = []
    clustered_fids = []
    cluster_info = []
    
    for cluster_idx, cluster in enumerate(clusters):
        if len(cluster) == 1:
            # Single point cluster
            idx = cluster[0]
            clustered_coordinates.append(coordinates[idx])
            clustered_names.append(names[idx])
            clustered_folder_paths.append(folder_paths[idx])
            clustered_categories.append(categories[idx] if idx < len(categories) else None)
            clustered_fids.append(fids[idx] if idx < len(fids) else 'N/A')
            cluster_info.append({
                'original_indices': cluster,
                'point_count': 1,
                'representative_name': names[idx]
            })
        else:
            # Multi-point cluster - use centroid and combine names
            cluster_coords = [coordinates[idx] for idx in cluster]
            cluster_names = [names[idx] for idx in cluster]
            cluster_fids = [fids[idx] if idx < len(fids) else 'N/A' for idx in cluster]
            
            # Calculate centroid
            avg_lon = sum(coord[0] for coord in cluster_coords) / len(cluster_coords)
            avg_lat = sum(coord[1] for coord in cluster_coords) / len(cluster_coords)
            
            # Create combined name
            if len(cluster_names) <= 3:
                combined_name = f"Cluster({', '.join(cluster_names)})"
            else:
                combined_name = f"Cluster({cluster_names[0]}, {cluster_names[1]}, +{len(cluster_names)-2} more)"
            
            # Use the folder path of the first point in cluster
            representative_folder = folder_paths[cluster[0]]
            representative_category = categories[cluster[0]] if cluster[0] < len(categories) else None
            
            # Create combined FID
            unique_fids = list(set(fid for fid in cluster_fids if fid != 'N/A'))
            if unique_fids:
                combined_fid = f"CLUSTER_{cluster_idx}({','.join(unique_fids[:3])})"
            else:
                combined_fid = f"CLUSTER_{cluster_idx}"
            
            clustered_coordinates.append((avg_lon, avg_lat))
            clustered_names.append(combined_name)
            clustered_folder_paths.append(representative_folder)
            clustered_categories.append(representative_category)
            clustered_fids.append(combined_fid)
            
            cluster_info.append({
                'original_indices': cluster,
                'point_count': len(cluster),
                'representative_name': combined_name,
                'original_names': cluster_names
            })
            
            print(f"  Cluster {cluster_idx + 1}: {len(cluster)} points -> {combined_name}")
    
    return clustered_coordinates, clustered_names, clustered_folder_paths, clustered_categories, clustered_fids, cluster_info

def optimize_cluster_path(distances, cluster):
    """
    Find a good path through points in a cluster using nearest neighbor only.
    """
    if len(cluster) <= 2:
        return cluster, sum(distances[cluster[i]][cluster[i+1]] for i in range(len(cluster)-1))
    
    # Use simple nearest neighbor
    path = [cluster[0]]
    remaining = set(cluster[1:])
    
    # Build path using nearest neighbor
    while remaining:
        current = path[-1]
        nearest = min(remaining, key=lambda x: distances[current][x])
        path.append(nearest)
        remaining.remove(nearest)
    
    # Calculate total distance
    total_distance = sum(distances[path[i]][path[i+1]] for i in range(len(path)-1))
    return path, total_distance

def optimize_cluster_sequence(distances, clusters):
    """
    Find a good sequence to visit clusters using a simple nearest neighbor approach.
    """
    if len(clusters) <= 2:
        return list(range(len(clusters)))
    
    # Start with the first cluster
    sequence = [0]
    remaining = set(range(1, len(clusters)))
    
    # For each cluster, find its nearest unvisited neighbor
    while remaining:
        current_cluster = clusters[sequence[-1]]
        
        # Find nearest cluster by minimum distance between any points
        min_dist = float('inf')
        nearest_cluster_idx = None
        
        for next_idx in remaining:
            next_cluster = clusters[next_idx]
            # Check minimum distance between any points in the clusters
            for p1 in current_cluster:
                for p2 in next_cluster:
                    dist = distances[p1][p2]
                    if dist < min_dist:
                        min_dist = dist
                        nearest_cluster_idx = next_idx
        
        sequence.append(nearest_cluster_idx)
        remaining.remove(nearest_cluster_idx)
    
    return sequence

def simulated_annealing_tsp(distances, cooling_rate=0.95, initial_temp=10.0, stopping_temp=0.1):
    """
    Solve the TSP using a fast clustering approach.
    """
    # Find clusters of nearby points
    clusters = find_clusters(distances)
    print(f"\nFound {len(clusters)} clusters:")
    for i, cluster in enumerate(clusters):
        print(f"Cluster {i+1}: {len(cluster)} points")
    
    # Optimize path within each cluster
    cluster_paths = []
    for i, cluster in enumerate(clusters):
        print(f"Optimizing path for cluster {i+1}...")
        path, distance = optimize_cluster_path(distances, cluster)
        cluster_paths.append(path)
    
    # Find sequence to visit clusters
    print("Finding best sequence to visit clusters...")
    cluster_sequence = optimize_cluster_sequence(distances, clusters)
    
    # Combine all paths
    final_path = []
    for cluster_idx in cluster_sequence:
        final_path.extend(cluster_paths[cluster_idx])
    
    # Calculate total distance
    total_distance = sum(distances[final_path[i]][final_path[i+1]] 
                        for i in range(len(final_path)-1))
    
    return final_path, total_distance

def calculate_travel_miles(distances, path):
    """
    Calculate the travel miles (distances >= 100 miles) between points.
    """
    travel_segments = []
    total_travel_miles = 0
    last_long_segment = -1  # Index of last point in a long segment
    
    for i in range(len(path)-1):
        dist = distances[path[i]][path[i+1]]
        if dist >= 100:
            # Only count if not immediately after another long segment
            if i > last_long_segment + 1:
                travel_segments.append((path[i], path[i+1], dist))
                total_travel_miles += dist
            last_long_segment = i + 1
    
    return travel_segments, total_travel_miles

def print_summary(results):
    """Print a summary of the processing results"""
    if not results:
        print("\n=== Summary ===")
        print("No results to display.")
        return

    print("\n=== Processing Summary ===")
    print(f"File: {results['file']}")
    print(f"Total points processed: {results['points']}")
    print(f"Total path distance (includes all segments): {results['total_distance']:.2f} miles")
    print(f"Of which, travel miles (segments ≥100 miles): {results['travel_miles']:.2f} miles")
    print(f"Number of long segments (≥100 miles): {results['travel_segments']}")
    
    if 'categories' in results and results['categories']:
        print("\nPoints by category:")
        for category, count in results['categories'].items():
            print(f"  {category}: {count} points")

def create_path_kml(coordinates, names, folder_paths, path, distances, output_file, all_points_data_for_kml):
    """Create a KML file showing the shortest path with color-coded segments"""
    # all_points_data_for_kml is a list of dicts: {'coord': (lon,lat), 'name': str, 'type': 'kml'/'user_start'/'user_end', 'original_kml_path': str}
    
    def escape_xml(text):
        """Escape special characters for XML"""
        return (str(text)
                .replace('&', '&amp;')
                .replace('<', '&lt;')
                .replace('>', '&gt;')
                .replace('"', '&quot;')
                .replace("'", '&apos;'))
    
    kml_content = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<kml xmlns="http://www.opengis.net/kml/2.2">',
        '<Document>',
        '  <name>Shortest Path</name>',
        '  <Style id="normalLineStyle">',
        '    <LineStyle>',
        '      <color>ffff0000</color>',  # Blue
        '      <width>3</width>',
        '    </LineStyle>',
        '  </Style>',
        '  <Style id="travelLineStyle">',
        '    <LineStyle>',
        '      <color>ff0000ff</color>',  # Red
        '      <width>4</width>',
        '    </LineStyle>',
        '  </Style>',
        '  <Style id="startPointStyle">',
        '    <IconStyle>',
        '      <color>ff00ff00</color>',  # Green
        '      <scale>1.2</scale>',
        '      <Icon>',
        '        <href>http://maps.google.com/mapfiles/kml/paddle/grn-stars.png</href>',
        '      </Icon>',
        '    </IconStyle>',
        '  </Style>',
        '  <Style id="endPointStyle">',
        '    <IconStyle>',
        '      <color>ff0000ff</color>',  # Red
        '      <scale>1.2</scale>',
        '      <Icon>',
        '        <href>http://maps.google.com/mapfiles/kml/paddle/red-stars.png</href>',
        '      </Icon>',
        '    </IconStyle>',
        '  </Style>',
        '  <Style id="waypointStyle">',
        '    <IconStyle>',
        '      <scale>0.8</scale>',
        '      <Icon>',
        '        <href>http://maps.google.com/mapfiles/kml/paddle/wht-blank.png</href>',
        '      </Icon>',
        '    </IconStyle>',
        '  </Style>',
        '  <Folder>',
        '    <name>Points</name>'
    ]
    
    # Create a mapping from original indices (of all_points_data_for_kml) to path order
    path_order_map = {idx_in_all_points_data_for_kml: i for i, idx_in_all_points_data_for_kml in enumerate(path)}
    
    # Add placemarks for all points that are part of the path
    for i, point_data_idx in enumerate(path): # path contains indices from all_points_data_for_kml
        point_info = all_points_data_for_kml[point_data_idx]
        lon, lat = point_info['coord']
        point_name_on_map = ""
        style_id = "waypointStyle"
        
        order_num = i + 1

        if point_info['type'] == 'user_start' or (i == 0 and not any(p['type'] == 'user_start' for p in all_points_data_for_kml)):
            point_name_on_map = f"START ({point_info['name']})"
            style_id = "startPointStyle"
        elif point_info['type'] == 'user_end' or (i == len(path) - 1 and not any(p['type'] == 'user_end' for p in all_points_data_for_kml)):
            point_name_on_map = f"END ({point_info['name']})"
            style_id = "endPointStyle"
        else:
            point_name_on_map = f"#{order_num} ({point_info['name']})"
            style_id = "waypointStyle"

        description_parts = [
            f"Original Name: {escape_xml(point_info['name'])}",
            f"Visit Order: {order_num} of {len(path)}"
        ]
        if point_info['type'] == 'kml' and point_info.get('original_kml_path'):
            description_parts.append(f"KML Path: {escape_xml(point_info['original_kml_path'])}")
        

        kml_content.extend([
            '    <Placemark>',
            f'      <name>{escape_xml(point_name_on_map)}</name>',
            '      <description>',
            '        ' + '<br/>'.join(description_parts),
            '      </description>',
            f'      <styleUrl>#{style_id}</styleUrl>',
            '      <Point>',
            f'        <coordinates>{lon},{lat},0</coordinates>',
            '      </Point>',
            '    </Placemark>'
        ])
    
    kml_content.append('  </Folder>')
    kml_content.append('  <Folder>')
    kml_content.append('    <name>Path Segments</name>')
    
    # Add line segments (without return to start)
    for i in range(len(path)-1):
        from_point_data_idx = path[i]
        to_point_data_idx = path[i+1]
        
        from_point_info = all_points_data_for_kml[from_point_data_idx]
        to_point_info = all_points_data_for_kml[to_point_data_idx]
        
        dist = distances[from_point_data_idx][to_point_data_idx]
        
        # Choose style based on distance
        style_id = "travelLineStyle" if dist >= 300 else "normalLineStyle"
        
        kml_content.extend([
            '    <Placemark>',
            f'      <name>Segment {i+1} ({escape_xml(from_point_info["name"])}) to {i+2} ({escape_xml(to_point_info["name"])})</name>',
            '      <description>',
            f'From: {escape_xml(from_point_info["name"])} (Order #{i+1})',
            f'To: {escape_xml(to_point_info["name"])} (Order #{i+2})',
            f'Distance: {dist:.2f} miles',
            '      </description>',
            f'      <styleUrl>#{style_id}</styleUrl>',
            '      <LineString>',
            '        <tessellate>1</tessellate>',
            '        <coordinates>',
            f'          {from_point_info["coord"][0]},{from_point_info["coord"][1]},0',
            f'          {to_point_info["coord"][0]},{to_point_info["coord"][1]},0',
            '        </coordinates>',
            '      </LineString>',
            '    </Placemark>'
        ])
    
    kml_content.extend([
        '  </Folder>',
        '</Document>',
        '</kml>'
    ])
    
    # Create output directory if it doesn't exist
    output_dir = os.path.dirname(output_file)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"Created directory: {output_dir}")
    
    # Write the KML file
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(kml_content))
    
    print(f"\nPath visualization saved to: {output_file}")
    print("- Blue lines: Normal segments (<100 miles)")
    print("- Red lines: Travel segments (≥100 miles)")
    print("- Points are labeled with their visit order (START, #2, #3, ..., END)")

def process_kml_file(kml_file, output_folder):
    """Process a single KML file"""
    print(f"\n=== Processing {kml_file} ===")
    
    # Extract coordinates and names from the KML file
    coordinates, names, folder_paths, categories, fids = extract_coordinates_from_kml(kml_file)
    point_count = len(coordinates)
    
    print(f"Number of points found: {point_count}")
    
    if point_count == 0:
        print("No points found in the file.")
        return None
    
    if point_count == 1:
        print("Only one point found. No path calculation needed.")
        return {
            'file': kml_file,
            'points': 1,
            'total_distance': 0,
            'travel_miles': 0,
            'travel_segments': 0,
            'categories': None,
            'output_file': None
        }
    
    # Calculate category statistics
    category_counts = {}
    if any(categories):
        for cat in categories:
            if cat:
                category_counts[cat] = category_counts.get(cat, 0) + 1
    
    # Display some sample points
    print("\nSample points (up to 5):")
    for i in range(min(5, point_count)):
        lon, lat = coordinates[i]
        category_info = f", Category: {categories[i]}" if categories[i] else ""
        print(f"  {i+1}. {names[i]} ({folder_paths[i]}{category_info}): Lon={lon:.6f}, Lat={lat:.6f}")
    
    # Calculate distance matrix
    print("\nCalculating distances between all points...")
    distances = np.zeros((point_count, point_count))
    
    for i in range(point_count):
        for j in range(i+1, point_count):
            lon1, lat1 = coordinates[i]
            lon2, lat2 = coordinates[j]
            dist = haversine(lon1, lat1, lon2, lat2)
            distances[i][j] = dist
            distances[j][i] = dist
    
    # Find shortest path using simulated annealing
    print("Finding shortest path using simulated annealing algorithm...")
    start_time = time.time()
    path, total_distance = simulated_annealing_tsp(distances)
    end_time = time.time()
    
    # Calculate travel miles
    travel_segments, total_travel_miles = calculate_travel_miles(distances, path)
    
    # Print results
    print(f"\nResults for {kml_file}:")
    print(f"Number of points: {point_count}")
    print(f"Computation time: {end_time - start_time:.2f} seconds")
    print(f"Total distance: {total_distance:.2f} miles")
    print(f"Travel miles (segments >=100 miles): {total_travel_miles:.2f} miles")
    print(f"Number of long travel segments: {len(travel_segments)}")
    
    if len(travel_segments) > 0:
        print("\nLong travel segments (>=100 miles):")
        for i, (from_idx, to_idx, dist) in enumerate(travel_segments):
            print(f"  {i+1}. {names[from_idx]} to {names[to_idx]}: {dist:.2f} miles")
    
    # Create path visualization KML
    base_name = os.path.splitext(os.path.basename(kml_file))[0]
    output_kml = os.path.join(output_folder, f"{base_name}_path.kml")
    
    # Prepare data for KML generation (similar to all_points_data_for_kml in web version)
    kml_points_for_path_kml = []
    for i_kml, coord_kml in enumerate(coordinates):
        kml_points_for_path_kml.append({
            'coord': coord_kml,
            'name': names[i_kml],
            'fid': fids[i_kml] if i_kml < len(fids) else 'N/A',
            'type': 'kml', # All are KML points here
            'original_kml_path': folder_paths[i_kml]
        })

    create_path_kml(coordinates, names, folder_paths, path, distances, output_kml, kml_points_for_path_kml)
    
    return {
        'file': kml_file,
        'points': point_count,
        'total_distance': total_distance,
        'travel_miles': total_travel_miles,
        'travel_segments': len(travel_segments),
        'categories': category_counts if category_counts else None,
        'output_file': output_kml
    }

def process_kml_file_for_web(kml_file, output_folder_for_kml_path, user_start_coord=None, user_end_coord=None, user_stop_points=None, travel_mode='flying'):
    """
    Process a KML file for web application usage.
    Returns detailed path information and saves the path KML to output_folder_for_kml_path.
    Allows for user-defined start and end coordinates, and optional stop points to visit.
    
    user_stop_points: list of dicts, each with:
        - 'coord': [lon, lat] coordinates
        - 'visitAfter': integer, visit after this many points
    """
    print(f"\n=== Processing {kml_file} for web with custom start: {user_start_coord}, custom end: {user_end_coord} ===")
    if user_stop_points:
        print(f"Stop points: {user_stop_points}")
    
    kml_coordinates, kml_names, kml_folder_paths, kml_categories, kml_fids = extract_coordinates_from_kml(kml_file)
    original_kml_points_count = len(kml_coordinates)
    
    print(f"Number of KML points found: {original_kml_points_count}")

    # Apply smart clustering for driving mode to balance speed and accuracy
    if original_kml_points_count > 1000:  # Only cluster if we have many points
        # More aggressive clustering for driving mode to reduce API calls and prevent timeouts
        if travel_mode == 'driving':
            if original_kml_points_count > 200:
                clustering_radius = 0.25  # 1320 feet (quarter mile) for huge datasets
                print(f"Large driving dataset ({original_kml_points_count} points), using aggressive clustering (1320ft) to prevent timeouts")
            elif original_kml_points_count > 100:
                clustering_radius = 0.19  # 1000 feet for large datasets
                print(f"Large driving dataset ({original_kml_points_count} points), using moderate clustering (1000ft)")
            elif original_kml_points_count > 50:
                clustering_radius = 0.14  # 750 feet for medium datasets
                print(f"Driving mode: using standard clustering (750ft)")
            else:
                clustering_radius = 0.095  # 500 feet for small datasets
                print(f"Driving mode: using light clustering (500ft)")
        else:
            # Flying mode can use more aggressive clustering
            if original_kml_points_count > 200:
                clustering_radius = 0.19  # 1000 feet for very large datasets
                print(f"Large flying dataset ({original_kml_points_count} points), using aggressive clustering (1000ft)")
            elif original_kml_points_count > 100:
                clustering_radius = 0.14  # 750 feet for large datasets
                print(f"Large flying dataset ({original_kml_points_count} points), using moderate clustering (750ft)")
            else:
                clustering_radius = 0.095  # 500 feet for normal datasets
                print(f"Flying mode: using standard clustering (500ft)")
            
        kml_coordinates, kml_names, kml_folder_paths, kml_categories, kml_fids, cluster_info = cluster_nearby_points(
            kml_coordinates, kml_names, kml_folder_paths, kml_categories, kml_fids, 
            radius_miles=clustering_radius
        )
        kml_points_count = len(kml_coordinates)
        print(f"After clustering: {kml_points_count} representative points")
        
        # For driving mode, give user feedback about processing time
        if travel_mode == 'driving':
            if kml_points_count > 100:
                print(f"LARGE DATASET: {kml_points_count} points in driving mode.")
                print("• Using aggressive clustering to reduce processing time")
                print("• Only longer segments (≥2 miles) will use actual road routes")
                print("• Estimated processing time: 3-8 minutes")
            elif kml_points_count > 50:
                print(f"MEDIUM DATASET: {kml_points_count} points in driving mode.")
                print("• Estimated processing time: 1-3 minutes")
            else:
                print(f"SMALL DATASET: {kml_points_count} points in driving mode.")
                print("• Estimated processing time: 30-60 seconds")
    else:
        kml_points_count = original_kml_points_count
        cluster_info = []
        print("Skipping clustering for small datasets")

    # This list will store all points for TSP: KML points + custom start/end + stops
    # Each item: {'coord': (lon,lat), 'name': str, 'type': 'kml'/'user_start'/'user_end'/'user_stop', 'original_kml_path': str_or_None}
    all_points_data_for_tsp = []
    
    # Add KML points (now potentially clustered)
    for i in range(kml_points_count):
        all_points_data_for_tsp.append({
            'coord': kml_coordinates[i],
            'name': kml_names[i],
            'fid': kml_fids[i] if i < len(kml_fids) else 'N/A',
            'type': 'kml',
            'original_kml_path': kml_folder_paths[i]
        })

    fixed_start_idx_tsp = None
    fixed_end_idx_tsp = None
    stop_indices = []  # Will store indices of stop points in all_points_data_for_tsp

    if user_start_coord:
        # Check if user_start_coord is identical to an existing KML point
        existing_kml_match_idx = -1
        for i, p_data in enumerate(all_points_data_for_tsp):
            if p_data['type'] == 'kml' and \
               abs(p_data['coord'][0] - user_start_coord[0]) < 1e-6 and \
               abs(p_data['coord'][1] - user_start_coord[1]) < 1e-6:
                existing_kml_match_idx = i
                break
        
        if existing_kml_match_idx != -1:
            all_points_data_for_tsp[existing_kml_match_idx]['name'] = f"USER START ({all_points_data_for_tsp[existing_kml_match_idx]['name']})"
            all_points_data_for_tsp[existing_kml_match_idx]['type'] = 'user_start_kml' # Mark as KML point designated as start
            fixed_start_idx_tsp = existing_kml_match_idx
            print(f"User start point matches KML point: {all_points_data_for_tsp[existing_kml_match_idx]['name']}")
        else:
            all_points_data_for_tsp.append({
                'coord': user_start_coord,
                'name': "Custom User Start",
                'fid': 'USER_START',
                'type': 'user_start',
                'original_kml_path': None
            })
            fixed_start_idx_tsp = len(all_points_data_for_tsp) - 1
            print(f"Added custom user start point at index {fixed_start_idx_tsp}")


    if user_end_coord:
        existing_kml_match_idx = -1
        for i, p_data in enumerate(all_points_data_for_tsp):
            # Ensure not to match the same point if start and end are identical custom points
            # or if it's already marked as the start point that matched a KML point
            if p_data['type'] == 'kml' and \
               abs(p_data['coord'][0] - user_end_coord[0]) < 1e-6 and \
               abs(p_data['coord'][1] - user_end_coord[1]) < 1e-6 and \
               i != fixed_start_idx_tsp : # Avoid re-marking if start and end are same KML point
                existing_kml_match_idx = i
                break
        
        if existing_kml_match_idx != -1:
            all_points_data_for_tsp[existing_kml_match_idx]['name'] = f"USER END ({all_points_data_for_tsp[existing_kml_match_idx]['name']})"
            all_points_data_for_tsp[existing_kml_match_idx]['type'] = 'user_end_kml' # Mark as KML point designated as end
            fixed_end_idx_tsp = existing_kml_match_idx
            print(f"User end point matches KML point: {all_points_data_for_tsp[existing_kml_match_idx]['name']}")

        else:
            # If user_end_coord is same as user_start_coord (and it was a custom non-KML point)
            if fixed_start_idx_tsp is not None and \
               all_points_data_for_tsp[fixed_start_idx_tsp]['type'] == 'user_start' and \
               abs(all_points_data_for_tsp[fixed_start_idx_tsp]['coord'][0] - user_end_coord[0]) < 1e-6 and \
               abs(all_points_data_for_tsp[fixed_start_idx_tsp]['coord'][1] - user_end_coord[1]) < 1e-6:
                
                all_points_data_for_tsp[fixed_start_idx_tsp]['name'] = "Custom User Start/End"
                all_points_data_for_tsp[fixed_start_idx_tsp]['type'] = 'user_start_end'
                all_points_data_for_tsp[fixed_start_idx_tsp]['fid'] = 'USER_START_END'
                fixed_end_idx_tsp = fixed_start_idx_tsp
                print(f"User start and end are the same custom point.")
            else: # Add as a new custom end point
                all_points_data_for_tsp.append({
                    'coord': user_end_coord,
                    'name': "Custom User End",
                    'fid': 'USER_END',
                    'type': 'user_end',
                    'original_kml_path': None
                })
                fixed_end_idx_tsp = len(all_points_data_for_tsp) - 1
                print(f"Added custom user end point at index {fixed_end_idx_tsp}")

    # Process stop points if provided
    stop_points_info = []  # Will store info about stops: {index, visitAfter}
    
    if user_stop_points and isinstance(user_stop_points, list) and len(user_stop_points) > 0:
        for i, stop_point in enumerate(user_stop_points):
            if not stop_point.get('coord') or not isinstance(stop_point['coord'], list) or len(stop_point['coord']) != 2:
                print(f"Warning: Invalid stop point coordinates for stop {i+1}. Skipping.")
                continue
                
            # Check if stop point matches any existing point
            stop_coord = stop_point['coord']
            existing_kml_match_idx = -1
            
            # Skip if matches start or end point
            start_match = fixed_start_idx_tsp is not None and \
                          abs(all_points_data_for_tsp[fixed_start_idx_tsp]['coord'][0] - stop_coord[0]) < 1e-6 and \
                          abs(all_points_data_for_tsp[fixed_start_idx_tsp]['coord'][1] - stop_coord[1]) < 1e-6
                          
            end_match = fixed_end_idx_tsp is not None and \
                        abs(all_points_data_for_tsp[fixed_end_idx_tsp]['coord'][0] - stop_coord[0]) < 1e-6 and \
                        abs(all_points_data_for_tsp[fixed_end_idx_tsp]['coord'][1] - stop_coord[1]) < 1e-6
            
            if start_match or end_match:
                print(f"Warning: Stop point {i+1} matches start or end point. Skipping.")
                continue
                
            # Check if matches a KML point
            for j, p_data in enumerate(all_points_data_for_tsp):
                if p_data['type'] == 'kml' and \
                   abs(p_data['coord'][0] - stop_coord[0]) < 1e-6 and \
                   abs(p_data['coord'][1] - stop_coord[1]) < 1e-6:
                    existing_kml_match_idx = j
                    break
            
            visit_after = int(stop_point.get('visitAfter', 0))
            if visit_after <= 0:
                visit_after = 10  # Default if not specified or invalid
                
            if existing_kml_match_idx != -1:
                # Mark existing KML point as a stop
                all_points_data_for_tsp[existing_kml_match_idx]['name'] = f"STOP {i+1} ({all_points_data_for_tsp[existing_kml_match_idx]['name']})"
                all_points_data_for_tsp[existing_kml_match_idx]['type'] = 'user_stop_kml'
                all_points_data_for_tsp[existing_kml_match_idx]['fid'] = f'USER_STOP_{i+1}'
                stop_points_info.append({
                    'index': existing_kml_match_idx,
                    'visitAfter': visit_after
                })
                print(f"Stop point {i+1} matches KML point: {all_points_data_for_tsp[existing_kml_match_idx]['name']}, visit after {visit_after} points")
            else:
                # Add as a new custom stop point
                all_points_data_for_tsp.append({
                    'coord': stop_coord,
                    'name': f"Custom Stop {i+1}",
                    'fid': f'USER_STOP_{i+1}',
                    'type': 'user_stop',
                    'original_kml_path': None
                })
                stop_idx = len(all_points_data_for_tsp) - 1
                stop_points_info.append({
                    'index': stop_idx,
                    'visitAfter': visit_after
                })
                print(f"Added custom stop point {i+1} at index {stop_idx} to visit after {visit_after} points")
    
    current_total_points_for_tsp = len(all_points_data_for_tsp)
    
    if current_total_points_for_tsp == 0:
        print("No KML points and no custom points to process.")
        return {
            'file': kml_file, 'points': 0, 'kml_points_count': 0, 'total_distance': 0, 
            'travel_miles': 0, 'travel_segments_count': 0, 'output_kml_filename': None,
            'all_kml_coordinates': [], 'all_kml_names': [], 'all_kml_folder_paths': [],
            'path_coordinates': [], 'path_indices': [], 'ordered_names_on_path': [], 
            'segment_distances': [], 'all_kml_fids': [], 'ordered_fids_on_path': []
        }

    base_name = os.path.splitext(os.path.basename(kml_file))[0]
    output_kml_filename = f"{base_name}_path.kml"
    output_kml_full_path = os.path.join(output_folder_for_kml_path, output_kml_filename)

    if current_total_points_for_tsp == 1:
        print("Only one point to process. No path calculation needed.")
        point_data = all_points_data_for_tsp[0]
        # Create KML for the single point
        create_path_kml(
            [point_data['coord']], [point_data['name']], 
            [point_data.get('original_kml_path', 'N/A')], 
            [0], np.array([[0]]), output_kml_full_path, all_points_data_for_tsp # Pass all_points_data for KML context
        )
        return {
            'file': kml_file, 'points': 1, 'kml_points_count': kml_points_count, 
            'total_distance': 0, 'travel_miles': 0, 'travel_segments_count': 0,
            'output_kml_filename': output_kml_filename,
            'all_kml_coordinates': kml_coordinates,
            'all_kml_names': kml_names,
            'all_kml_folder_paths': kml_folder_paths,
            'all_kml_fids': kml_fids,
            'path_coordinates': [point_data['coord']],
            'path_indices': [0], # Index within all_points_data_for_tsp
            'ordered_names_on_path': [point_data['name']],
            'ordered_fids_on_path': [point_data.get('fid', 'N/A')],
            'segment_distances': []
        }

    print(f"\nTotal points for TSP (KML + Custom): {current_total_points_for_tsp}")
    print(f"Fixed start index for TSP: {fixed_start_idx_tsp}, Fixed end index for TSP: {fixed_end_idx_tsp}")
    print(f"Travel mode: {travel_mode}")
    if stop_points_info:
        for i, stop_info in enumerate(stop_points_info):
            print(f"Stop {i+1} - Index: {stop_info['index']}, Visit after: {stop_info['visitAfter']} points")

    # Calculate distance matrix with realistic driving vs flying differences
    print(f"Calculating distances between all points for {travel_mode} mode...")
    distances_tsp = np.zeros((current_total_points_for_tsp, current_total_points_for_tsp))
    
    if travel_mode == 'driving':
        # Cheap estimate for TSP ordering only (no Matrix / Directions here).
        # Reported miles are recomputed later via batched Mapbox Directions on the final path.
        print("Using driving distance multipliers for path optimization only (no Matrix API)")
        for i in range(current_total_points_for_tsp):
            for j in range(i + 1, current_total_points_for_tsp):
                lon1, lat1 = all_points_data_for_tsp[i]['coord']
                lon2, lat2 = all_points_data_for_tsp[j]['coord']
                straight_line_dist = haversine(lon1, lat1, lon2, lat2)
                
                # Apply realistic driving multipliers based on distance
                if straight_line_dist < 1:  # Very short distances
                    multiplier = 1.4  # 40% longer (city streets, turns)
                elif straight_line_dist < 5:  # Short distances  
                    multiplier = 1.3  # 30% longer (local roads)
                elif straight_line_dist < 20:  # Medium distances
                    multiplier = 1.25  # 25% longer (rural roads)
                elif straight_line_dist < 100:  # Long distances
                    multiplier = 1.2  # 20% longer (highways, efficient routing)
                else:  # Very long distances
                    multiplier = 1.15  # 15% longer (interstate highways)
                
                driving_dist = straight_line_dist * multiplier
                distances_tsp[i][j] = driving_dist
                distances_tsp[j][i] = driving_dist
        print(f"Applied driving multipliers for TSP ordering (15-40% longer than straight-line)")
    else:
        # Flying mode uses pure haversine (great-circle distances)
        for i in range(current_total_points_for_tsp):
            for j in range(i + 1, current_total_points_for_tsp):
                lon1, lat1 = all_points_data_for_tsp[i]['coord']
                lon2, lat2 = all_points_data_for_tsp[j]['coord']
                dist = haversine(lon1, lat1, lon2, lat2)
                distances_tsp[i][j] = dist
                distances_tsp[j][i] = dist
        print(f"Using pure great-circle distances for flying mode")
    
    print(f"Successfully calculated {travel_mode} mode distances")
    
    print("Finding shortest path...")
    start_time = time.time()
    
    # If there are stop points, we need a specialized pathfinding approach
    if stop_points_info:
        print("Using specialized algorithm for path with stops.")
        final_path_indices_tsp = plan_path_with_stops(
            distances_tsp,
            current_total_points_for_tsp,
            fixed_start_idx_tsp,
            fixed_end_idx_tsp,
            stop_points_info
        )
        
        # Calculate total distance from the path
        total_distance = 0
        for i in range(len(final_path_indices_tsp) - 1):
            from_idx = final_path_indices_tsp[i]
            to_idx = final_path_indices_tsp[i + 1]
            total_distance += distances_tsp[from_idx][to_idx]
            
        # Print the final path for debugging
        print("\nFinal path with stops:")
        for i, idx in enumerate(final_path_indices_tsp):
            stop_info = ""
            if fixed_start_idx_tsp is not None and idx == fixed_start_idx_tsp:
                stop_info = " (START)"
            elif fixed_end_idx_tsp is not None and idx == fixed_end_idx_tsp:
                stop_info = " (END)"
            else:
                for stop in stop_points_info:
                    if idx == stop['index']:
                        stop_info = f" (STOP, visit after {stop['visitAfter']} points)"
                        break
                        
            print(f"{i+1}: Point {idx} - {all_points_data_for_tsp[idx]['name']}{stop_info}")
            
    else:
        # Use existing algorithms without stops
        if fixed_start_idx_tsp is not None or fixed_end_idx_tsp is not None:
            print("Using Nearest Neighbor TSP with fixed points.")
            final_path_indices_tsp, total_distance = nearest_neighbor_tsp_with_fixed_points(
                distances_tsp, 
                current_total_points_for_tsp,
                fixed_start_idx_tsp,
                fixed_end_idx_tsp
            )
        else:
            # Use faster algorithm for large datasets
            if current_total_points_for_tsp > 50:
                print("Using fast Nearest Neighbor TSP for large dataset (may not be optimal but much faster).")
                final_path_indices_tsp, total_distance = nearest_neighbor_tsp_with_fixed_points(
                    distances_tsp, current_total_points_for_tsp, None, None
                )
            else:
                print("Using Simulated Annealing TSP (clustering based).")
                final_path_indices_tsp, total_distance = simulated_annealing_tsp(distances_tsp)
        
    end_time = time.time()

    # Find indices where stop points actually occur in the path
    stop_indices_in_path = []
    for i, idx in enumerate(final_path_indices_tsp):
        for stop_info in stop_points_info:
            if idx == stop_info['index']:
                stop_indices_in_path.append(i)
                print(f"Stop point found in path at position {i+1} (index {idx})")

    path_coordinates_line = [all_points_data_for_tsp[idx]['coord'] for idx in final_path_indices_tsp]
    ordered_names_on_path = [all_points_data_for_tsp[idx]['name'] for idx in final_path_indices_tsp]
    ordered_fids_on_path = [all_points_data_for_tsp[idx].get('fid', 'N/A') for idx in final_path_indices_tsp]

    segment_distances_on_path = []
    for i in range(len(final_path_indices_tsp) - 1):
        from_idx = final_path_indices_tsp[i]
        to_idx = final_path_indices_tsp[i+1]
        segment_distances_on_path.append(distances_tsp[from_idx][to_idx])

    # For driving mode: replace estimated segment miles with real Mapbox Directions
    # distances on the FINAL path only (batched Directions calls — no Matrix API).
    # TSP still uses cheap haversine×multipliers; only the reported miles use Mapbox.
    total_actual_driving_miles = None
    if travel_mode == 'driving' and len(path_coordinates_line) >= 2:
        mapbox_leg_miles = get_mapbox_driving_leg_distances(path_coordinates_line)
        mapbox_resolved = 0
        fallback_used = 0
        for i, api_miles in enumerate(mapbox_leg_miles):
            if api_miles is not None:
                segment_distances_on_path[i] = api_miles
                mapbox_resolved += 1
            else:
                fallback_used += 1  # keep multiplier estimate already in segment_distances_on_path

        total_distance = float(sum(segment_distances_on_path))
        total_actual_driving_miles = total_distance
        print(f"Driving miles from Mapbox Directions: {total_distance:.2f} miles "
              f"({mapbox_resolved} API legs, {fallback_used} estimate fallbacks)")

    # Get actual driving route geometries if in driving mode (for map visualization only)
    driving_route_geometries = []
    if travel_mode == 'driving':
        num_segments = len(final_path_indices_tsp) - 1
        print("Getting driving route geometries for visualization...")
        
        # MUCH more conservative approach to avoid timeouts
        # Only get driving routes for longer segments to minimize API calls
        segments_needing_api = []
        very_short_segments = 0
        
        # Use higher threshold to reduce API calls significantly
        min_distance_threshold = 2.0  # Only get driving routes for segments >= 2 miles
        
        for i in range(num_segments):
            segment_dist = segment_distances_on_path[i]
            if segment_dist >= min_distance_threshold:
                segments_needing_api.append(i)
            else:
                very_short_segments += 1
        
        print(f"Conservative approach: {len(segments_needing_api)} segments need API calls (≥{min_distance_threshold} miles), {very_short_segments} short segments use straight lines")
        
        # Limit total API calls to prevent timeouts
        max_api_calls = 30  # Hard limit to prevent timeouts
        if len(segments_needing_api) > max_api_calls:
            print(f"Too many segments ({len(segments_needing_api)}) would require API calls. Limiting to {max_api_calls} longest segments.")
            # Sort by distance and take only the longest segments
            segments_with_distances = []
            for i in segments_needing_api:
                segment_dist = segment_distances_on_path[i]
                segments_with_distances.append((i, segment_dist))
            
            # Sort by distance (descending) and take top segments
            segments_with_distances.sort(key=lambda x: x[1], reverse=True)
            segments_needing_api = [seg[0] for seg in segments_with_distances[:max_api_calls]]
            print(f"Selected {len(segments_needing_api)} longest segments for driving routes")
        
        # Initialize all segments with straight lines first
        for i in range(num_segments):
            from_idx = final_path_indices_tsp[i]
            to_idx = final_path_indices_tsp[i+1]
            start_coord = all_points_data_for_tsp[from_idx]['coord']
            end_coord = all_points_data_for_tsp[to_idx]['coord']
            driving_route_geometries.append([start_coord, end_coord])
        
        # Get driving routes with proper rate limiting
        if segments_needing_api:
            print(f"Getting {len(segments_needing_api)} driving routes with careful rate limiting...")
            successful_routes = 0
            
            for idx, i in enumerate(segments_needing_api):
                from_idx = final_path_indices_tsp[i]
                to_idx = final_path_indices_tsp[i+1]
                
                start_coord = all_points_data_for_tsp[from_idx]['coord']
                end_coord = all_points_data_for_tsp[to_idx]['coord']
                segment_dist = segment_distances_on_path[i]
                
                print(f"  Getting route {idx+1}/{len(segments_needing_api)} ({segment_dist:.1f} miles)...")
                
                # Proper delay for rate limiting (Mapbox allows ~600 requests/minute)
                if idx > 0:
                    time.sleep(0.2 if os.getenv('MAPBOX_ACCESS_TOKEN') else 1.0)  # the free server asks for at most 1 request per second
                
                route_geometry = get_driving_route_geometry_robust(start_coord, end_coord)
                
                if route_geometry:
                    driving_route_geometries[i] = route_geometry  # Replace the straight line
                    successful_routes += 1
                    print(f"    ✓ Got route with {len(route_geometry)} points")
                else:
                    print(f"    ✗ Failed to get route, using straight line")
            
            print(f"Successfully got {successful_routes}/{len(segments_needing_api)} driving routes")
            if successful_routes > 0:
                print(f"✓ {successful_routes} segments will show actual road routes")
            if len(segments_needing_api) - successful_routes > 0:
                print(f"• {len(segments_needing_api) - successful_routes} segments fell back to straight lines")
            if very_short_segments > 0:
                print(f"• {very_short_segments} short segments (<{min_distance_threshold} miles) use straight lines")

    # Travel miles must use the (possibly Mapbox-updated) segment distances
    travel_segments_info = []
    total_travel_miles = 0.0
    for i, dist in enumerate(segment_distances_on_path):
        if dist >= 100:
            travel_segments_info.append((i, dist))
            total_travel_miles += dist
    
    print(f"\nResults for {kml_file}:")
    print(f"Computation time: {end_time - start_time:.2f} seconds")
    print(f"Total distance: {total_distance:.2f} miles")
    print(f"Travel miles (segments >=100 miles): {total_travel_miles:.2f} miles")
    
    # Keep KML segment labels consistent with Mapbox-updated path distances
    for i in range(len(final_path_indices_tsp) - 1):
        a = final_path_indices_tsp[i]
        b = final_path_indices_tsp[i + 1]
        distances_tsp[a][b] = segment_distances_on_path[i]
        distances_tsp[b][a] = segment_distances_on_path[i]

    # Pass all_points_data_for_tsp to create_path_kml for richer KML point info
    create_path_kml([], [], [], final_path_indices_tsp, distances_tsp, output_kml_full_path, all_points_data_for_tsp)


    return {
        'file': kml_file,
        'points': len(final_path_indices_tsp), # Actual number of points in the generated path
        'kml_points_count': kml_points_count,
        'original_kml_points_count': original_kml_points_count,  # Before clustering
        'total_distance': total_distance,
        'travel_miles': total_travel_miles,
        'travel_segments_count': len(travel_segments_info),
        'output_kml_filename': output_kml_filename,
        'all_kml_coordinates': kml_coordinates, 
        'all_kml_names': kml_names,
        'all_kml_folder_paths': kml_folder_paths,
        'all_kml_fids': kml_fids,
        'path_coordinates': path_coordinates_line, 
        'path_indices': final_path_indices_tsp, # Indices relative to all_points_data_for_tsp
        'ordered_names_on_path': ordered_names_on_path,
        'ordered_fids_on_path': ordered_fids_on_path,
        'segment_distances': segment_distances_on_path,
        'stop_indices': stop_indices_in_path,  # Indices in the path where stops occur
        'driving_route_geometries': driving_route_geometries,
        'cluster_info': cluster_info,  # Information about clustering
        'actual_driving_miles': total_actual_driving_miles  # Mapbox Directions road distance
    }

def plan_path_with_stops(distances, num_points, start_idx=None, end_idx=None, stop_points_info=None):
    """
    Plan a path that visits stops after specified numbers of points.
    
    Args:
        distances: Distance matrix between all points
        num_points: Total number of points
        start_idx: Index of the start point (or None)
        end_idx: Index of the end point (or None)
        stop_points_info: List of dicts, each with keys:
            - 'index': index of the stop point in the distance matrix
            - 'visitAfter': number of points to visit before this stop
    
    Returns:
        List of point indices forming the complete path
    """
    if not stop_points_info:
        # If no stops, use the standard TSP algorithm
        path, _ = nearest_neighbor_tsp_with_fixed_points(distances, num_points, start_idx, end_idx)
        return path
    
    # Sort stop points by visitAfter value (for initial ordering only)
    stop_points_info = sorted(stop_points_info, key=lambda x: x['visitAfter'])
    
    # Gather all indices
    all_indices = set(range(num_points))
    
    # Remove fixed points from the available set
    fixed_points = set()
    if start_idx is not None:
        fixed_points.add(start_idx)
    if end_idx is not None:
        fixed_points.add(end_idx)
    for stop in stop_points_info:
        fixed_points.add(stop['index'])
    
    # Points available for the main path (excluding fixed points)
    available_indices = all_indices - fixed_points
    
    # Initialize the path with the start point
    path = []
    if start_idx is not None:
        path.append(start_idx)
    
    # Track current position in the path building process
    current_position = path[-1] if path else None
    
    # Process each stop in order
    for i, stop_info in enumerate(stop_points_info):
        stop_idx = stop_info['index']
        visit_after = max(1, stop_info['visitAfter'])  # Ensure at least 1 point visited
        
        print(f"Planning route to stop {i+1}: need to visit {visit_after} points before reaching it.")
        
        # Find a path from current position to the stop, passing through 'visit_after' points
        if visit_after > 0 and available_indices:
            # Calculate how many points we can actually visit (may be limited by available points)
            points_to_visit = min(visit_after, len(available_indices))
            
            # Build path to this stop going through the requested number of points
            sub_path = []
            remaining = set(available_indices)  # Work with a copy
            
            for _ in range(points_to_visit):
                if not remaining:
                    break
                    
                # Find next point (nearest to current position)
                if current_position is None:
                    # If no current position, start with any point
                    next_point = list(remaining)[0]
                else:
                    # Find nearest neighbor
                    next_point = min(remaining, key=lambda p: distances[current_position][p])
                
                sub_path.append(next_point)
                remaining.remove(next_point)
                current_position = next_point
            
            # Add the sub-path to the main path
            path.extend(sub_path)
            
            # Update available indices - remove points we've just used
            available_indices -= set(sub_path)
        
        # Now add the stop point
        if stop_idx not in path:
            path.append(stop_idx)
            current_position = stop_idx
    
    # Process remaining points and add the end point
    remaining_indices = available_indices.copy()
    
    if remaining_indices:
        # Use current position as starting point
        current = current_position
        
        # If we need to end at a specific point, plan path to it
        if end_idx is not None and end_idx not in path:
            # Try to visit all remaining points before reaching end
            while remaining_indices:
                next_point = min(remaining_indices, 
                                key=lambda p: distances[current][p])
                path.append(next_point)
                remaining_indices.remove(next_point)
                current = next_point
            
            # Finally add the end point
            path.append(end_idx)
        else:
            # No fixed end, just visit remaining points
            while remaining_indices:
                next_point = min(remaining_indices, 
                                key=lambda p: distances[current][p])
                path.append(next_point)
                remaining_indices.remove(next_point)
                current = next_point
    elif end_idx is not None and end_idx not in path:
        # If all other points used but end point not yet added
        path.append(end_idx)
    
    # Verify all points are included in the path
    expected_count = len(all_indices)
    actual_count = len(set(path))
    print(f"Path includes {actual_count} unique points out of {expected_count} total points")
    
    return path

def directions_url(coords_string, mapbox_token):
    """Road routing uses Mapbox when a token is set. Without a token it uses the free
    OpenStreetMap routing server (OSRM), which answers in the same format. requests
    leaves out the access_token parameter when it is None."""
    if mapbox_token:
        return f"https://api.mapbox.com/directions/v5/mapbox/driving/{coords_string}"
    return f"https://router.project-osrm.org/route/v1/driving/{coords_string}"


def get_mapbox_driving_leg_distances(path_coords, mapbox_token=None, max_waypoints_per_request=25):
    """
    Get real driving distances (miles) for each consecutive leg of a path using
    Mapbox Directions API — NOT the Matrix API.

    Batches waypoints (max 25 per request) so a path of N points costs roughly
    ceil((N-1)/24) Directions requests instead of N*(N-1)/2 Matrix elements.

    Args:
        path_coords: list of (lon, lat) along the final path, in order
        mapbox_token: Mapbox access token
        max_waypoints_per_request: Mapbox Directions limit (25)

    Returns:
        list of floats (miles) for each leg, same length as len(path_coords)-1.
        None entries mean that leg's API call failed (caller should fall back).
    """
    if mapbox_token is None:
        mapbox_token = os.getenv('MAPBOX_ACCESS_TOKEN')

    num_legs = len(path_coords) - 1
    if num_legs <= 0:
        return []

    # Overlap chunks by 1 waypoint so legs are contiguous across batches.
    # 25 waypoints => 24 legs per request.
    max_legs_per_request = max_waypoints_per_request - 1
    leg_distances_miles = [None] * num_legs
    meters_to_miles = 1.0 / 1609.344

    chunk_starts = list(range(0, num_legs, max_legs_per_request))
    print(f"Fetching Mapbox Directions distances for {num_legs} legs "
          f"in {len(chunk_starts)} batched request(s) (no Matrix API)...")

    for chunk_idx, start_leg in enumerate(chunk_starts):
        end_leg = min(start_leg + max_legs_per_request, num_legs)
        # Waypoints covering legs [start_leg, end_leg)
        chunk_coords = path_coords[start_leg:end_leg + 1]
        coords_string = ';'.join(f"{c[0]},{c[1]}" for c in chunk_coords)

        url = directions_url(coords_string, mapbox_token)
        # overview=false: we only need leg distances here (cheaper/faster response).
        # Geometry for the map is fetched separately where needed.
        params = {
            'access_token': mapbox_token,
            'overview': 'false',
            'geometries': 'geojson',
        }

        if chunk_idx > 0:
            time.sleep(0.25 if mapbox_token else 1.0)  # stay well under rate limits

        success = False
        for attempt in range(3):
            try:
                response = requests.get(url, params=params, timeout=30)

                if response.status_code == 429:
                    retry_after = response.headers.get('Retry-After', '2')
                    wait_time = min(int(retry_after), 10)
                    print(f"  Batch {chunk_idx + 1}: rate limited, waiting {wait_time}s...")
                    time.sleep(wait_time)
                    continue

                if response.status_code != 200:
                    print(f"  Batch {chunk_idx + 1}: HTTP {response.status_code}")
                    if attempt < 2:
                        time.sleep(1.0 * (attempt + 1))
                        continue
                    break

                data = response.json()
                routes = data.get('routes') or []
                if not routes:
                    print(f"  Batch {chunk_idx + 1}: no routes returned "
                          f"(code={data.get('code')}, message={data.get('message')})")
                    break

                legs = routes[0].get('legs') or []
                expected_legs = end_leg - start_leg
                if len(legs) != expected_legs:
                    print(f"  Batch {chunk_idx + 1}: expected {expected_legs} legs, got {len(legs)}")
                    # Still use whatever legs we got
                for i, leg in enumerate(legs):
                    if start_leg + i >= num_legs:
                        break
                    dist_m = leg.get('distance')
                    if dist_m is not None:
                        leg_distances_miles[start_leg + i] = dist_m * meters_to_miles
                success = True
                filled = sum(1 for d in leg_distances_miles[start_leg:end_leg] if d is not None)
                print(f"  Batch {chunk_idx + 1}/{len(chunk_starts)}: "
                      f"legs {start_leg + 1}–{end_leg} → {filled}/{expected_legs} distances OK")
                break

            except requests.exceptions.Timeout:
                print(f"  Batch {chunk_idx + 1}: timeout (attempt {attempt + 1}/3)")
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
            except requests.exceptions.RequestException as e:
                print(f"  Batch {chunk_idx + 1}: request error: {e}")
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
            except Exception as e:
                print(f"  Batch {chunk_idx + 1}: unexpected error: {e}")
                break

        if not success:
            print(f"  Batch {chunk_idx + 1}: FAILED — those legs will use estimate fallback")

    ok = sum(1 for d in leg_distances_miles if d is not None)
    print(f"Mapbox Directions distances: {ok}/{num_legs} legs resolved")
    return leg_distances_miles


def get_driving_route_geometry_robust(start_coord, end_coord, mapbox_token=None):
    """
    Robust version of driving route geometry with proper error handling and rate limiting.
    Optimized for reliability over speed.
    """
    # Get token from environment if not provided
    if mapbox_token is None:
        mapbox_token = os.getenv('MAPBOX_ACCESS_TOKEN')
    
    coords_string = f"{start_coord[0]},{start_coord[1]};{end_coord[0]},{end_coord[1]}"
    
    url = directions_url(coords_string, mapbox_token)
    params = {
        'access_token': mapbox_token,
        'geometries': 'geojson',
        'overview': 'full'  # Full geometry so the route follows actual roads, not simplified shortcuts
    }
    
    max_retries = 3
    base_delay = 1.0
    
    for attempt in range(max_retries):
        try:
            response = requests.get(url, params=params, timeout=15)
            
            if response.status_code == 429:  # Rate limited
                retry_after = response.headers.get('Retry-After', '2')
                wait_time = min(int(retry_after), 10)  # Cap at 10 seconds
                print(f"      Rate limited, waiting {wait_time}s...")
                time.sleep(wait_time)
                continue
            
            if response.status_code == 200:
                data = response.json()
                if 'routes' in data and len(data['routes']) > 0:
                    route = data['routes'][0]
                    if 'geometry' in route and 'coordinates' in route['geometry']:
                        return route['geometry']['coordinates']
                else:
                    print(f"      No routes found in API response")
                    return None
            else:
                print(f"      API returned status {response.status_code}")
                if attempt < max_retries - 1:
                    time.sleep(base_delay * (attempt + 1))
                    continue
                return None
        
        except requests.exceptions.Timeout:
            print(f"      Request timeout (attempt {attempt + 1}/{max_retries})")
            if attempt < max_retries - 1:
                time.sleep(base_delay * (attempt + 1))
                continue
            return None
        except requests.exceptions.RequestException as e:
            print(f"      Request error: {e}")
            if attempt < max_retries - 1:
                time.sleep(base_delay * (attempt + 1))
                continue
            return None
        except Exception as e:
            print(f"      Unexpected error: {e}")
            return None
    
    return None

def get_driving_route_geometry_fast(start_coord, end_coord, mapbox_token=None):
    """
    Fast version of driving route geometry with minimal retries and faster timeouts.
    Optimized for speed over reliability.
    """
    # Get token from environment if not provided
    if mapbox_token is None:
        mapbox_token = os.getenv('MAPBOX_ACCESS_TOKEN')
    
    coords_string = f"{start_coord[0]},{start_coord[1]};{end_coord[0]},{end_coord[1]}"
    
    url = directions_url(coords_string, mapbox_token)
    params = {
        'access_token': mapbox_token,
        'geometries': 'geojson',
        'overview': 'full'  # Full geometry so the route follows actual roads, not simplified shortcuts
    }
    
    try:
        response = requests.get(url, params=params, timeout=10)  # Shorter timeout
        
        if response.status_code == 429:  # Rate limited
            time.sleep(0.5)  # Quick retry
            response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if 'routes' in data and len(data['routes']) > 0:
                route = data['routes'][0]
                if 'geometry' in route and 'coordinates' in route['geometry']:
                    return route['geometry']['coordinates']
        
        return None
        
    except:
        return None  # Fast fail, no detailed error handling

def get_driving_route_geometry(start_coord, end_coord, mapbox_token=None):
    """
    Get actual driving route geometry between two points using Mapbox Directions API.
    Returns the route coordinates for visualization.
    
    Args:
        start_coord: (lon, lat) tuple for start point
        end_coord: (lon, lat) tuple for end point
        mapbox_token: Mapbox API access token
    
    Returns:
        List of [lon, lat] coordinates representing the driving route, or None if failed
    """
    # Get token from environment if not provided
    if mapbox_token is None:
        mapbox_token = os.getenv('MAPBOX_ACCESS_TOKEN')
    
    coords_string = f"{start_coord[0]},{start_coord[1]};{end_coord[0]},{end_coord[1]}"
    
    url = directions_url(coords_string, mapbox_token)
    params = {
        'access_token': mapbox_token,
        'geometries': 'geojson',
        'overview': 'full'
    }
    
    max_retries = 5  # Increased retries for better reliability
    base_delay = 2.0  # Start with 2 second delay (more conservative)
    
    for attempt in range(max_retries):
        try:
            # Add delay between requests to respect rate limits
            if attempt > 0:
                delay = base_delay * (2 ** attempt)  # Exponential backoff
                print(f"      Rate limited, waiting {delay:.1f} seconds before retry {attempt + 1}/{max_retries}")
                time.sleep(delay)
            
            response = requests.get(url, params=params, timeout=30)
            
            if response.status_code == 429:  # Too Many Requests
                if attempt < max_retries - 1:
                    # Extract retry-after header if available
                    retry_after = response.headers.get('Retry-After')
                    if retry_after:
                        wait_time = int(retry_after)
                        print(f"      Rate limited, server suggests waiting {wait_time} seconds")
                        time.sleep(wait_time)
                    else:
                        # If no retry-after header, use longer delay
                        wait_time = base_delay * (3 ** attempt)  # More aggressive backoff
                        print(f"      Rate limited, waiting {wait_time:.1f} seconds")
                        time.sleep(wait_time)
                    continue
                else:
                    print(f"      ERROR: Rate limit exceeded after {max_retries} attempts, falling back to straight line")
                    return None
            
            response.raise_for_status()
            
            data = response.json()
            
            if 'routes' in data and len(data['routes']) > 0:
                route = data['routes'][0]
                if 'geometry' in route and 'coordinates' in route['geometry']:
                    return route['geometry']['coordinates']
            
            return None
            
        except requests.exceptions.RequestException as e:
            if attempt < max_retries - 1:
                print(f"Request failed (attempt {attempt + 1}/{max_retries}): {e}")
                continue
            else:
                print(f"ERROR getting driving route geometry after {max_retries} attempts: {e}")
                return None
    
    return None

def main():
    """Main function to process all KML files in the filtered_points folder"""
    # Define input and output folders
    input_folder = "book"
    output_folder = "book_miles"
    
    # Check if the input folder exists
    if not os.path.exists(input_folder):
        print(f"Error: Input folder '{input_folder}' not found.")
        print("Please create this folder and add your KML files to it.")
        return
    
    # Create output folder if it doesn't exist
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        print(f"Created output folder: {output_folder}")
    
    # Get all KML files in the input folder
    kml_files = [os.path.join(input_folder, f) for f in os.listdir(input_folder) 
                if f.lower().endswith('.kml') and os.path.isfile(os.path.join(input_folder, f))]
    
    if not kml_files:
        print(f"No KML files found in {input_folder}.")
        return
    
    print(f"Found {len(kml_files)} KML files to process.")
    
    # Process each KML file
    results = []
    for kml_file in kml_files:
        result = process_kml_file(kml_file, output_folder)
        if result:
            results.append(result)
    
    # Print final summary for all files
    print("\n" + "="*60)
    print("OVERALL SUMMARY")
    print("="*60)
    print(f"Total files processed: {len(results)}")
    
    # Sort results by total distance
    results.sort(key=lambda x: x['total_distance'], reverse=True)
    
    print("\nResults by total distance (descending):")
    print("-" * 100)
    print(f"{'File':<40} {'Points':<8} {'Total Miles':<15} {'Travel Miles':<15} {'Long Segments':<15}")
    print("-" * 100)
    
    for result in results:
        base_name = os.path.basename(result['file'])
        print(f"{base_name:<40} {result['points']:<8} {result['total_distance']:.2f} miles {result['travel_miles']:.2f} miles {result['travel_segments']:<15}")
    
    # Calculate totals
    total_points = sum(r['points'] for r in results)
    total_distance = sum(r['total_distance'] for r in results)
    total_travel_miles = sum(r['travel_miles'] for r in results)
    total_segments = sum(r['travel_segments'] for r in results)
    
    print("-" * 100)
    print(f"{'TOTALS':<40} {total_points:<8} {total_distance:.2f} miles {total_travel_miles:.2f} miles {total_segments:<15}")
    
    print("\nAll path visualizations saved to folder: " + os.path.abspath(output_folder))

if __name__ == "__main__":
    # Set random seed for reproducibility
    random.seed(42)
    main()
