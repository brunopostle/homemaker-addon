// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2024 Bruno Postle <bruno@postle.net>
/**
 * rooms-document.js — convert between the editor's rooms and a rooms document.
 *
 * A rooms document is what is saved as rooms.json, autosaved, posted to the
 * server and read by rooms2ifc.py.  Its room vertices are IFC plan coordinates,
 * [x, y] with x = east and y = north.  The editor's rooms have Three.js [x, z]
 * vertices, where z points south, so y = -z.  Without the change of sign the
 * building is mirrored.
 *
 * Documents saved by the editor before this conversion existed have no "format"
 * and have [x, z] vertices, they are loaded unchanged so they look as they were
 * drawn.
 */

export const FORMAT  = "homemaker-rooms";
export const VERSION = 1;

// 0 - n rather than -n, there is no need for negative zeros
const _flip = vertices => vertices.map(([x, n]) => [x, 0 - n]);

/** Editor rooms → rooms document. */
export function roomsToDocument(rooms, name = "My Building") {
    return {
        format:  FORMAT,
        version: VERSION,
        name,
        rooms: rooms.map((r) => ({
            vertices:    _flip(r.vertices),
            elevation:   r.elevation,
            height:      r.height,
            face_styles: r.face_styles,
            stylename:   r.stylename,
            usage:       r.usage,
        })),
    };
}

/**
 * Rooms document → list of rooms with [x, z] vertices, or null if there are no
 * rooms.  Vertex order is kept, so face_styles still match their walls.  Rooms
 * that aren't polygons are skipped.
 */
export function documentToRooms(data) {
    if (!Array.isArray(data?.rooms)) return null;
    const isPlan = data.format === FORMAT;
    return data.rooms
        .filter((r) => r.vertices?.length >= 3 && r.vertices[0]?.length === 2)
        .map((r) => ({
            ...r,
            vertices: isPlan ? _flip(r.vertices) : r.vertices.map((v) => [...v]),
        }));
}
