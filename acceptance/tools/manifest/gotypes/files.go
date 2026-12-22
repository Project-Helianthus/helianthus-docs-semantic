package main

// The whole-file closure reads the files of one donor package from their
// syntax only. It needs two facts that text matching cannot give: which
// identifiers are bound inside a function, so that they are not a use of a
// package declaration of the same name, and what package initialization
// writes.

import (
	"go/ast"
	"go/build"
	"go/parser"
	"go/token"
	"io"
	"os"
	"sort"
	"strings"
	"unicode/utf8"
)

type outFileInit struct {
	File   string   `json:"file"`
	Names  []string `json:"names"`
	Writes []string `json:"writes"`
}

type filesOutput struct {
	// Locals holds, per file, the character offsets of the identifiers that
	// stand for a binding inside a function.
	Locals map[string][]int `json:"locals"`
	Inits  []outFileInit    `json:"inits"`
}

// locals reports the identifiers of a file that stand for a parameter,
// receiver, result, type parameter, label or local declaration, as the
// parser's scopes bind them. A field name is not one of them.
func locals(file *ast.File) map[*ast.Ident]bool {
	packageLevel := map[token.Pos]bool{}
	fields := map[*ast.Ident]bool{}
	for _, decl := range file.Decls {
		switch item := decl.(type) {
		case *ast.FuncDecl:
			packageLevel[item.Name.Pos()] = true
		case *ast.GenDecl:
			for _, spec := range item.Specs {
				switch declared := spec.(type) {
				case *ast.TypeSpec:
					packageLevel[declared.Name.Pos()] = true
				case *ast.ValueSpec:
					for _, name := range declared.Names {
						packageLevel[name.Pos()] = true
					}
				}
			}
		}
	}
	members := func(list *ast.FieldList) {
		if list == nil {
			return
		}
		for _, field := range list.List {
			for _, name := range field.Names {
				fields[name] = true
			}
		}
	}
	ast.Inspect(file, func(node ast.Node) bool {
		switch item := node.(type) {
		case *ast.StructType:
			members(item.Fields)
		case *ast.InterfaceType:
			members(item.Methods)
		}
		return true
	})
	out := map[*ast.Ident]bool{}
	ast.Inspect(file, func(node ast.Node) bool {
		id, ok := node.(*ast.Ident)
		if !ok || id.Obj == nil || fields[id] {
			return true
		}
		if at := id.Obj.Pos(); at.IsValid() && !packageLevel[at] {
			out[id] = true
		}
		return true
	})
	return out
}

func runFiles(in input) filesOutput {
	out := filesOutput{Locals: map[string][]int{}, Inits: []outFileInit{}}
	names := make([]string, 0, len(in.Files))
	for rel := range in.Files {
		names = append(names, rel)
	}
	sort.Strings(names)
	fset := token.NewFileSet()
	var files []*ast.File
	bound := map[*ast.Ident]bool{}
	for _, rel := range names {
		// A file that does not parse completely gives the facts of the part
		// that does; what is missing stays a use of a package declaration.
		parsed, _ := parser.ParseFile(fset, rel, in.Files[rel], 0)
		if parsed == nil {
			continue
		}
		files = append(files, parsed)
		var offsets []int
		for id := range locals(parsed) {
			bound[id] = true
			offset := fset.Position(id.Pos()).Offset
			offsets = append(offsets, utf8.RuneCountInString(in.Files[rel][:offset]))
		}
		sort.Ints(offsets)
		out.Locals[rel] = offsets
	}
	variables, callables := map[string]bool{}, map[string]bool{}
	for _, file := range files {
		for _, decl := range file.Decls {
			switch item := decl.(type) {
			case *ast.FuncDecl:
				if item.Recv == nil {
					callables[item.Name.Name] = true
				}
			case *ast.GenDecl:
				if item.Tok != token.VAR {
					continue
				}
				for _, spec := range item.Specs {
					if value, ok := spec.(*ast.ValueSpec); ok {
						for _, name := range value.Names {
							variables[name.Name] = true
						}
					}
				}
			}
		}
	}
	resolve := initNames{
		variable: func(id *ast.Ident) (string, bool) {
			return id.Name, !bound[id] && variables[id.Name]
		},
		callee: func(expr ast.Expr) (string, bool) {
			id, ok := expr.(*ast.Ident)
			if !ok {
				return "", false
			}
			return id.Name, !bound[id] && callables[id.Name]
		},
	}
	// The path the file was read from, whatever a line directive calls it.
	path := func(file *ast.File) string { return fset.PositionFor(file.Pos(), false).Filename }
	test := func(rel string) bool { return strings.HasSuffix(rel, "_test.go") }
	declared := map[string]map[string]effects{}
	for _, file := range files {
		rel := path(file)
		if test(rel) {
			continue
		}
		declared[rel] = map[string]effects{}
		for _, decl := range file.Decls {
			if item, ok := decl.(*ast.FuncDecl); ok && item.Recv == nil && item.Body != nil && item.Name.Name != "init" {
				declared[rel][item.Name.Name] = effectsOf(item.Body, resolve)
			}
		}
	}
	builds := buildsOf(in.Files, declared)
	moved := map[string]bool{}
	for _, rel := range in.Moved {
		moved[rel] = true
	}
	for _, root := range packageRoots(files, path, test) {
		if moved[root.file] {
			continue
		}
		var including []map[string]bool
		for _, build := range builds {
			if build[root.file] {
				including = append(including, build)
			}
		}
		if len(including) == 0 {
			// No build is known to hold the file: every declaration counts.
			every := map[string]bool{}
			for rel := range declared {
				every[rel] = true
			}
			including = []map[string]bool{every}
		}
		found := map[string]bool{}
		for _, build := range including {
			functions := map[string]effects{}
			for rel := range build {
				for name, own := range declared[rel] {
					merged, ok := functions[name]
					if !ok {
						merged = effects{writes: map[string]bool{}, calls: map[string]bool{}}
						functions[name] = merged
					}
					for written := range own.writes {
						merged.writes[written] = true
					}
					for called := range own.calls {
						merged.calls[called] = true
					}
				}
			}
			for _, written := range reachedWrites(root.node, functions, resolve) {
				found[written] = true
			}
		}
		if len(found) == 0 {
			continue
		}
		record := outFileInit{File: root.file, Names: append([]string{}, root.names...)}
		for written := range found {
			record.Writes = append(record.Writes, written)
		}
		sort.Strings(record.Writes)
		out.Inits = append(out.Inits, record)
	}
	return out
}

// buildsOf lists the distinct sets of files of one directory that a build
// holds together, over the platforms, cgo and the custom tags the files name.
// With more custom tags than targetFor tries, it lists none.
func buildsOf(texts map[string]string, files map[string]map[string]effects) []map[string]bool {
	names := make([]string, 0, len(files))
	named := map[string]bool{}
	for rel := range files {
		names = append(names, rel)
		for _, tag := range constraintTags(texts[rel]) {
			named[tag] = true
		}
	}
	sort.Strings(names)
	var tags []string
	for tag := range named {
		tags = append(tags, tag)
	}
	sort.Strings(tags)
	if len(tags) > 8 {
		return nil
	}
	ctxt := build.Default
	current := ""
	ctxt.OpenFile = func(string) (io.ReadCloser, error) {
		text, ok := texts[current]
		if !ok {
			return nil, os.ErrNotExist
		}
		return io.NopCloser(strings.NewReader(text)), nil
	}
	var out []map[string]bool
	seen := map[string]bool{}
	for mask := 0; mask < 1<<len(tags); mask++ {
		ctxt.BuildTags = nil
		for index, tag := range tags {
			if mask&(1<<index) != 0 {
				ctxt.BuildTags = append(ctxt.BuildTags, tag)
			}
		}
		for _, goos := range accountOS {
			for _, goarch := range accountArch {
				for _, cgo := range []bool{false, true} {
					ctxt.GOOS, ctxt.GOARCH, ctxt.CgoEnabled = goos, goarch, cgo
					set := map[string]bool{}
					var key []string
					for _, rel := range names {
						current = rel
						base := rel[strings.LastIndex(rel, "/")+1:]
						if match, err := ctxt.MatchFile(".", base); err == nil && match {
							set[rel] = true
							key = append(key, rel)
						}
					}
					if joined := strings.Join(key, "\n"); !seen[joined] {
						seen[joined] = true
						out = append(out, set)
					}
				}
			}
		}
	}
	return out
}
