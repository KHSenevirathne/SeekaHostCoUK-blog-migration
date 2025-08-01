import mysql.connector
import psycopg2
import random
import string
import json
import os
import requests
from PIL import Image
from io import BytesIO
from datetime import datetime
import html
import re

def generate_document_id(length=24):
    """Generate a random document ID"""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))

def generate_hash(filename):
    """Generate a hash-like string for the image (without random suffix)"""
    name_without_ext = os.path.splitext(filename)[0]
    # Replace spaces and special chars with underscores
    clean_name = name_without_ext.replace('-', '_').replace(' ', '_')
    return clean_name

def get_image_info(image_path, base_url="https://www.seekahost.co.uk"):
    """Get image dimensions and size from URL or local path"""
    try:
        # Construct full URL
        if image_path.startswith('/'):
            image_url = base_url + image_path
        else:
            image_url = image_path
            
        # Try to get image from URL
        response = requests.get(image_url, timeout=10)
        if response.status_code == 200:
            img = Image.open(BytesIO(response.content))
            width, height = img.size
            size_kb = len(response.content) / 1024
            return width, height, round(size_kb, 2)
        else:
            # Return default values if image can't be accessed
            return 800, 600, 50.0
    except Exception as e:
        print(f"  Warning: Could not get image info for {image_path}: {e}")
        # Return default values
        return 800, 600, 50.0

def extract_first_image_name(images_json):
    """Extract the first image filename from the AIOSEO images JSON"""
    try:
        if not images_json:
            return None
            
        images_array = json.loads(images_json)
        if not images_array or len(images_array) == 0:
            return None
            
        first_image = images_array[0]
        image_loc = first_image.get('image:loc', '')
        
        if image_loc:
            # Extract filename from path
            filename = os.path.basename(image_loc)
            return filename, image_loc
        
        return None
    except (json.JSONDecodeError, KeyError, IndexError) as e:
        print(f"  Warning: Could not parse images JSON: {e}")
        return None

def get_next_postgres_id(cursor, table_name):
    """Get the next available ID for a PostgreSQL table"""
    cursor.execute(f"SELECT COALESCE(MAX(id), 0) + 1 FROM {table_name}")
    return cursor.fetchone()[0]

def generate_formats_json(filename, width, height, size_kb):
    """Generate the formats JSON for thumbnail"""
    name_without_ext = os.path.splitext(filename)[0]
    ext = os.path.splitext(filename)[1]
    hash_name = generate_hash(filename)
    
    formats = {
        "thumbnail": {
            "ext": ext,
            "url": f"/uploads/thumbnail_{name_without_ext}{ext}",
            "hash": f"thumbnail_{hash_name}",
            "mime": f"image/{ext[1:]}",
            "name": f"thumbnail_{name_without_ext}{ext}",
            "path": None,
            "size": min(size_kb * 0.3, 15.0),
            "width": min(width, 220),
            "height": min(height, 156),
            "sizeInBytes": int(min(size_kb * 0.3, 15.0) * 1024)
        }
    }
    
    return json.dumps(formats)

def fetch_categories_data(mysql_cursor):
    """Fetch categories data from MySQL and create lookup dictionaries"""
    print("Fetching category data from MySQL...")
    
    # Get category relationships
    relationships_query = """
    SELECT DISTINCT object_id, term_taxonomy_id 
    FROM wpvn_term_relationships 
    WHERE term_taxonomy_id IN (12, 13, 14, 15, 18, 21, 23, 25, 26, 28, 34, 36, 37, 38, 41, 47, 48, 78)
    """
    mysql_cursor.execute(relationships_query)
    relationships_data = mysql_cursor.fetchall()
    
    # Get category names
    terms_query = """
    SELECT term_id, name 
    FROM wpvn_terms
    """
    mysql_cursor.execute(terms_query)
    terms_data = mysql_cursor.fetchall()
    
    # Create lookup dictionaries
    terms_dict = {row['term_id']: row['name'].upper() for row in terms_data}
    post_categories = {}
    
    # Map post IDs to their categories
    for row in relationships_data:
        object_id = row['object_id']
        term_taxonomy_id = row['term_taxonomy_id']
        
        if term_taxonomy_id in terms_dict:
            category_name = terms_dict[term_taxonomy_id]
            post_categories[object_id] = category_name
    
    print(f"Found categories for {len(post_categories)} posts")
    print(f"Available categories: {set(post_categories.values())}")
    
    return post_categories

def clean_description(description):
    """Clean HTML entities and tags from description"""
    if not description:
        return None
    
    # Decode HTML entities
    cleaned = html.unescape(description)
    
    # Remove HTML tags
    cleaned = re.sub(r'<[^>]+>', '', cleaned)
    
    # Clean up extra whitespace
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    
    return cleaned if cleaned else None

def fetch_authors_data(mysql_cursor):
    """Fetch authors data from MySQL and create lookup dictionaries"""
    print("Fetching authors data from MySQL...")
    
    # Get users data
    users_query = """
    SELECT ID, display_name 
    FROM wpvn_users
    """
    mysql_cursor.execute(users_query)
    users_data = mysql_cursor.fetchall()
    
    # Get user descriptions
    descriptions_query = """
    SELECT user_id, meta_value 
    FROM wpvn_usermeta 
    WHERE meta_key = 'description'
    """
    mysql_cursor.execute(descriptions_query)
    descriptions_data = mysql_cursor.fetchall()
    
    # Create lookup dictionaries
    authors_dict = {row['ID']: row['display_name'] for row in users_data}
    descriptions_dict = {row['user_id']: clean_description(row['meta_value']) for row in descriptions_data}
    
    print(f"Found {len(authors_dict)} authors")
    print(f"Found {len(descriptions_dict)} author descriptions")
    print(f"Sample authors: {dict(list(authors_dict.items())[:5])}")
    
    # Sample cleaned descriptions for verification
    sample_descriptions = dict(list(descriptions_dict.items())[:3])
    print("Sample cleaned descriptions:")
    for user_id, desc in sample_descriptions.items():
        if desc:
            print(f"  User {user_id}: {desc[:100]}...")
    
    return authors_dict, descriptions_dict

def migrate_data():
    # Database connections
    mysql_config = {
        'host': 'localhost',
        'port': 3306,
        'database': 'admin_seekahost',
        'user': 'root',
        'password': 'redbird'
    }
    
    postgres_config = {
        'host': 'localhost',
        'port': 5431,
        'database': 'postgres',
        'user': 'postgres',
        'password': 'seekaHostcms123'
    }
    
    # Connect to databases
    print("Connecting to MySQL...")
    mysql_conn = mysql.connector.connect(**mysql_config)
    mysql_cursor = mysql_conn.cursor(dictionary=True)
    
    print("Connecting to PostgreSQL...")
    postgres_conn = psycopg2.connect(**postgres_config)
    postgres_cursor = postgres_conn.cursor()
    
    try:
        # Fetch category data
        post_categories = fetch_categories_data(mysql_cursor)
        
        # Fetch authors data
        authors_dict, descriptions_dict = fetch_authors_data(mysql_cursor)
        
        # Fetch data from MySQL
        print("Fetching posts data from MySQL...")
        posts_query = """
        SELECT ID, post_title, post_content, post_name, post_date, post_modified, post_author 
        FROM wpvn_posts 
        WHERE post_status='publish' AND post_type='post'
        """
        mysql_cursor.execute(posts_query)
        posts_data = mysql_cursor.fetchall()
        
        print("Fetching AIOSEO data from MySQL...")
        aioseo_query = """
        SELECT a.post_id, a.description, a.images 
        FROM wpvn_aioseo_posts a 
        INNER JOIN wpvn_posts p ON a.post_id = p.ID 
        WHERE p.post_status = 'publish' AND p.post_type = 'post'
        """
        mysql_cursor.execute(aioseo_query)
        aioseo_data = mysql_cursor.fetchall()
        
        # Create lookup dictionary for AIOSEO data
        aioseo_dict = {row['post_id']: row for row in aioseo_data}
        
        print(f"Found {len(posts_data)} posts to migrate")
        
        # Get starting IDs for PostgreSQL tables
        posts_start_id = get_next_postgres_id(postgres_cursor, 'posts')
        components_start_id = get_next_postgres_id(postgres_cursor, 'components_posts_post_primary_details')
        meta_start_id = get_next_postgres_id(postgres_cursor, 'components_posts_post_meta_data')
        author_start_id = get_next_postgres_id(postgres_cursor, 'components_author_author_names')
        posts_cmps_start_id = get_next_postgres_id(postgres_cursor, 'posts_cmps')
        files_start_id = get_next_postgres_id(postgres_cursor, 'files')
        files_related_start_id = get_next_postgres_id(postgres_cursor, 'files_related_mph')
        
        current_posts_id = posts_start_id
        current_components_id = components_start_id
        current_meta_id = meta_start_id
        current_author_id = author_start_id
        current_posts_cmps_id = posts_cmps_start_id
        current_files_id = files_start_id
        current_files_related_id = files_related_start_id
        
        # Process each post
        for post in posts_data:
            print(f"Processing post ID: {post['ID']} - {post['post_title'][:50]}...")
            
            # Get category for this post, default to 'BLOGGING' if not found
            post_category = post_categories.get(post['ID'], 'BLOGGING')
            print(f"  Category: {post_category}")
            
            # Get author name and description for this post
            author_id = post['post_author']
            author_name = authors_dict.get(author_id, 'Unknown Author')
            author_description = descriptions_dict.get(author_id, None)
            print(f"  Author: {author_name} (ID: {author_id})")
            if author_description:
                print(f"    Description: {author_description[:80]}...")
            
            # Generate document_id
            document_id = generate_document_id()
            
            # Insert into posts table (published version)
            posts_insert = """
            INSERT INTO posts (id, document_id, title, post_slug, content, created_at, updated_at, published_at, created_by_id, updated_by_id, locale)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            postgres_cursor.execute(posts_insert, (
                current_posts_id,
                document_id,
                post['post_title'],
                post['post_name'],  # post_slug from post_name
                post['post_content'],
                post['post_date'],
                post['post_modified'],
                post['post_modified'],  # published_at
                1,  # created_by_id
                1,  # updated_by_id
                None  # locale
            ))
            
            published_post_id = current_posts_id
            current_posts_id += 1
            
            # Insert into posts table (draft version - same document_id, no published_at)
            postgres_cursor.execute(posts_insert, (
                current_posts_id,
                document_id,
                post['post_title'],
                post['post_name'],  # post_slug from post_name
                post['post_content'],
                post['post_date'],
                post['post_modified'],
                None,  # published_at (NULL for draft)
                1,  # created_by_id
                1,  # updated_by_id
                None  # locale
            ))
            
            draft_post_id = current_posts_id
            current_posts_id += 1
            
            # Get AIOSEO data for this post
            aioseo = aioseo_dict.get(post['ID'], {'description': None, 'images': None})
            
            # Process image if available
            featured_image_id = None
            if aioseo.get('images'):
                image_info = extract_first_image_name(aioseo['images'])
                if image_info:
                    filename, image_path = image_info
                    print(f"  Processing image: {filename}")
                    
                    # Get image metadata
                    width, height, size_kb = get_image_info(image_path)
                    
                    # Generate image data
                    image_document_id = generate_document_id()
                    hash_name = generate_hash(filename)
                    ext = os.path.splitext(filename)[1]
                    mime_type = f"image/{ext[1:]}" if ext else "image/jpeg"
                    formats_json = generate_formats_json(filename, width, height, size_kb)
                    
                    # Insert into files table
                    files_insert = """
                    INSERT INTO files (
                        id, document_id, name, alternative_text, caption, width, height, 
                        formats, hash, ext, mime, size, url, preview_url, provider, 
                        provider_metadata, folder_path, created_at, updated_at, published_at, 
                        created_by_id, updated_by_id, locale
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    """
                    
                    # Generate random timestamps
                    created_at = datetime.now()
                    updated_at = created_at
                    published_at = created_at
                    
                    postgres_cursor.execute(files_insert, (
                        current_files_id,           # id
                        image_document_id,          # document_id
                        filename,                   # name
                        None,                       # alternative_text
                        None,                       # caption
                        width,                      # width
                        height,                     # height
                        formats_json,               # formats
                        hash_name,                  # hash
                        ext,                        # ext
                        mime_type,                  # mime
                        size_kb,                    # size
                        f"/uploads/{filename}",     # url
                        None,                       # preview_url
                        "local",                    # provider
                        None,                       # provider_metadata
                        "/",                        # folder_path
                        created_at,                 # created_at
                        updated_at,                 # updated_at
                        published_at,               # published_at
                        1,                          # created_by_id
                        1,                          # updated_by_id
                        None                        # locale
                    ))
                    
                    featured_image_id = current_files_id
                    current_files_id += 1
                    
                    # Insert into files_related_mph table - two records per image
                    files_related_insert = """
                    INSERT INTO files_related_mph (id, file_id, related_id, related_type, field, "order")
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """
                    
                    # Create relationships for both published and draft posts
                    for post_id in [published_post_id, draft_post_id]:
                        # Record 1: Featured image for post-primary-details
                        postgres_cursor.execute(files_related_insert, (
                            current_files_related_id,
                            featured_image_id,
                            post_id,
                            "posts.post-primary-details",
                            "featuredImage",
                            1.0
                        ))
                        current_files_related_id += 1
                        
                        # Record 2: Thumbnail for post-meta-data
                        postgres_cursor.execute(files_related_insert, (
                            current_files_related_id,
                            featured_image_id,
                            post_id,
                            "posts.post-meta-data",
                            "thumbnail",
                            1.0
                        ))
                        current_files_related_id += 1
            
            # Insert into components_posts_post_primary_details (for both published and draft)
            for post_id in [published_post_id, draft_post_id]:
                components_insert = """
                INSERT INTO components_posts_post_primary_details (id, excerpt, category, read_time, is_display_author)
                VALUES (%s, %s, %s, %s, %s)
                """
                postgres_cursor.execute(components_insert, (
                    post_id,
                    aioseo['description'],
                    post_category,
                    10,
                    'YES'
                ))
            
            # Insert into components_posts_post_meta_data (for both published and draft)
            for post_id in [published_post_id, draft_post_id]:
                meta_insert = """
                INSERT INTO components_posts_post_meta_data (id, meta_description, post_title, is_featured)
                VALUES (%s, %s, %s, %s)
                """
                postgres_cursor.execute(meta_insert, (
                    post_id,
                    aioseo['description'],
                    None,
                    'NO'
                ))
            
            # Insert into components_author_author_names (for both published and draft)
            for post_id in [published_post_id, draft_post_id]:
                author_insert = """
                INSERT INTO components_author_author_names (id, author_name, author_role, author_description)
                VALUES (%s, %s, %s, %s)
                """
                postgres_cursor.execute(author_insert, (
                    post_id,
                    author_name,
                    None,               # author_role
                    author_description
                ))
            
            # Insert into posts_cmps table (3 entries per post, for both published and draft)
            for post_id in [published_post_id, draft_post_id]:
                # Entry 1: post-primary-details
                posts_cmps_insert = """
                INSERT INTO posts_cmps (id, entity_id, cmp_id, component_type, field, "order")
                VALUES (%s, %s, %s, %s, %s, %s)
                """
                postgres_cursor.execute(posts_cmps_insert, (
                    current_posts_cmps_id,
                    post_id,
                    post_id,
                    'posts.post-primary-details',
                    'postPrimary',
                    None
                ))
                current_posts_cmps_id += 1
                
                # Entry 2: post-meta-data
                postgres_cursor.execute(posts_cmps_insert, (
                    current_posts_cmps_id,
                    post_id,
                    post_id,
                    'posts.post-meta-data',
                    'postMetadata',
                    None
                ))
                current_posts_cmps_id += 1
                
                # Entry 3: author-name
                postgres_cursor.execute(posts_cmps_insert, (
                    current_posts_cmps_id,
                    post_id,
                    post_id,
                    'author.author-name',
                    'authorDetails',
                    None
                ))
                current_posts_cmps_id += 1
        
        # Commit the transaction
        postgres_conn.commit()
        print("Migration completed successfully!")
        print(f"Migrated {len(posts_data)} posts")
        print(f"Created {len(posts_data) * 2} post records (published + draft)")
        print(f"Created {len(posts_data) * 6} component records")
        print(f"Created {current_files_id - files_start_id} file records")
        print(f"Created {current_files_related_id - files_related_start_id} file relationship records")
        
    except Exception as e:
        print(f"Error during migration: {e}")
        postgres_conn.rollback()
        raise
    
    finally:
        # Close connections
        mysql_cursor.close()
        mysql_conn.close()
        postgres_cursor.close()
        postgres_conn.close()
        print("Database connections closed")

if __name__ == "__main__":
    print("Starting MySQL to PostgreSQL migration with image processing...")
    migrate_data()
    print("Migration script completed!")