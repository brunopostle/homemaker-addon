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
 *
 * The editor cannot author raw faces, widgets or site data, but a document may
 * contain them (hand-edited, or produced by rooms2ifc.py).  documentToRooms()
 * stashes those fields here so roomsToDocument() can round-trip them unchanged.
 */

export const FORMAT  = "homemaker-rooms";
export const VERSION = 1;

// 0 - n rather than -n, there is no need for negative zeros
const _flip = vertices => vertices.map(([x, n]) => [x, 0 - n]);

// Fields the editor cannot display but must preserve across load → save.
let _extras = {};

/** Editor rooms → rooms document, preserving any raw faces/widgets/site. */
export function roomsToDocument(rooms, name = "My Building") {
    const doc = {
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
    if (_extras.faces?.length)   doc.faces   = _extras.faces;
    if (_extras.widgets?.length) doc.widgets  = _extras.widgets;
    if (_extras.site)            doc.site     = _extras.site;
    return doc;
}

/**
 * Rooms document → list of rooms with [x, z] vertices, or null if there are no
 * rooms.  Vertex order is kept, so face_styles still match their walls.  Rooms
 * that aren't polygons are skipped.
 *
 * Also stashes any faces, widgets and site fields for round-tripping.
 */
export function documentToRooms(data) {
    if (!Array.isArray(data?.rooms)) return null;
    _extras = {
        faces:   Array.isArray(data.faces)   ? data.faces   : undefined,
        widgets: Array.isArray(data.widgets) ? data.widgets : undefined,
        site:    data.site ?? undefined,
    };
    const isPlan = data.format === FORMAT;
    return data.rooms
        .filter((r) => r.vertices?.length >= 3 && r.vertices[0]?.length === 2)
        .map((r) => ({
            ...r,
            vertices: isPlan ? _flip(r.vertices) : r.vertices.map((v) => [...v]),
        }));
}
