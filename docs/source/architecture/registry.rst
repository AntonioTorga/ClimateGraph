Class registries
================

:mod:`ClimateGraph.utils.registry`

Purpose
-------

:class:`~ClimateGraph.utils.registry.RegistryMixin` makes an abstract base class
keep a registry of the subclasses that inherit from it. Subclassing is enough to be
registered and, for the families that declare config models, enough to appear in the
control file schema.

Adding a capability touches one file: the developer writes the subclass and nothing
outside it changes.

Building the schema
-------------------

Each registered class may declare a ``config`` model. The schema gathers them:
:mod:`ClimateGraph.config.plots` builds the models of ``layers:`` and
``decorations:`` from ``Primitive.registry`` and ``Decorator.registry``, as a
discriminated union on ``type``. Each model is given the spellings of the control file (``source``,
``reduce``, ``style``) and refuses unknown keys.

A new primitive's config model therefore joins the control file schema as soon as
its class exists.

The plot types of ``plots:`` are not a registry. They are fixed models in
:mod:`ClimateGraph.config.plots`, because each one is a preset the planner
translates into layers (see :doc:`products`). A new kind of figure is a new
primitive, used from ``custom``.

Adding a type
-------------

For a primitive or a decorator, the whole contract is:

.. code-block:: python

   class MyPrimitiveConfig(SubplotConfig):
       type: Literal["myprimitive"]

   class MyPrimitive(Primitive):
       config = MyPrimitiveConfig
       aliases = ["myprimitive", "myprim"]

       def render(self, ax, data, *, x, y, label):
           ...

The class is registered under its aliases, its config is part of the validated
schema, and ``type: myprimitive`` is usable in a ``layers:`` list.

Why Reader is different
-----------------------

:class:`~ClimateGraph.reader.Reader` keeps its own registration rather than using
this mixin, because its registry is two levels deep: ``{topology: {reader: class}}``.
``Reader.__init_subclass__`` enforces that every reader declares the topology it
belongs to, which is how a reader decides its form.

A control file names readers alone. :meth:`~ClimateGraph.reader.Reader.lookup`
finds a reader by name across every topology; a name registered under two topologies
resolves to the first.

A reader's options are not gathered into a union: each source's ``read:`` is
validated against the ``Options`` of the reader it names.
